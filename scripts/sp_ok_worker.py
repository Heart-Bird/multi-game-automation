"""Headless pure-Python runner for OK-SPA tasks (source mode).

Runs inside `.tools/OK-SPA/venv/Scripts/python.exe` with `use_gui=False` on
`.tools/OK-SPA/working`.  The task itself is selected from the platform catalog
by its class name.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import traceback
import unicodedata
from dataclasses import replace
from pathlib import Path
from threading import Event, Thread


def _parse_args():
    args = list(sys.argv[1:])
    override_path = None
    filtered = []
    index = 0
    while index < len(args):
        if args[index] == "--config-override" and index + 1 < len(args):
            override_path = Path(args[index + 1])
            index += 2
        else:
            filtered.append(args[index])
            index += 1
    task_key, result_path, stop_path = filtered[:3]
    return task_key, Path(result_path), Path(stop_path), override_path


def _load_overrides(path):
    if path and path.is_file():
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            return data
    return {}


def _select_cultivation_dungeon(boxes, dungeon_to_category):
    """Pick the topmost visible supported training dungeon from target-page OCR.

    The game's 培养目标 page lists missing materials together with the source
    and a 前往 button.  Only names in the ordinary AutoTrainingTask dungeon
    allow-list are eligible; non-stamina sources (采集区, world enemies) and
    the weekly party dungeon are deliberately left out.  The filter switch is
    respected as the player left it.
    """
    candidates = []
    for box in boxes or []:
        name = "".join(str(getattr(box, "name", "") or "").split())
        if name not in dungeon_to_category:
            continue
        try:
            y = float(getattr(box, "y", 0) or 0)
            x = float(getattr(box, "x", 0) or 0)
        except (TypeError, ValueError):
            continue
        candidates.append((y, x, name, box))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]))
    _, _, name, box = candidates[0]
    return name, dungeon_to_category[name], box


def _search_cultivation_choice(
    read, scroll, sleep, select, *,
    up_steps=3, down_steps=6, wheel=10, settle=0.5,
):
    """Read the target page, then search above and below the current view.

    The game remembers the target list's scroll position.  On 2026-12-28 a
    page left at the top showed no ordinary source in the viewport while
    ``护卫的刚韧`` was lower in the same 培养目标 list.  Upstream only wheeled
    up, so a row below the fold was never read.  Positive scroll counts are
    wheel-up (earlier rows); negative counts are wheel-down.  Keep both
    directions bounded: the caller still only selects a supported ordinary
    training dungeon from the page's missing-material rows.
    """

    def find():
        return select(read())

    # Let a list that is still populating settle before touching the wheel.
    for attempt in range(3):
        choice = find()
        if choice is not None:
            return choice
        if attempt < 2:
            sleep(settle)

    for direction, steps in ((1, up_steps), (-1, down_steps)):
        for _ in range(steps):
            scroll(0.52, 0.60, direction * wheel)
            sleep(settle)
            choice = find()
            if choice is not None:
                return choice
    return None


_MONEY_FARM_DUNGEON = "资金筹集"


def _money_farm_choice(dungeon_to_category):
    """Return (dungeon, category) for the money-farming fallback, or None."""
    category = (dungeon_to_category or {}).get(_MONEY_FARM_DUNGEON)
    if not category:
        return None
    return _MONEY_FARM_DUNGEON, str(category)


def _cultivation_choice_or_money(choice, dungeon_to_category):
    """Prefer a visible ordinary target source; otherwise farm money.

    Returns ``(dungeon, category, used_money_fallback)`` or ``None`` when
    neither an ordinary target source nor 资金筹集 is available.  A visible
    supported source is never replaced by the fallback.
    """
    if choice is not None:
        dungeon, category, _box = choice
        return dungeon, category, False
    fallback = _money_farm_choice(dungeon_to_category)
    if fallback is None:
        return None
    return fallback[0], fallback[1], True


_BATTLE_MODE_ALIASES = {
    "简化模式": "简化模式",
    "简化": "简化模式",
    "simple": "简化模式",
    "simplified": "简化模式",
    "经典模式": "经典模式",
    "经典": "经典模式",
    "classic": "经典模式",
}
_BATTLE_MODE_OPTIONS = ("简化模式", "经典模式")
_BATTLE_MODE_PAGE_MENU = "menu"
_BATTLE_MODE_PAGE_SETTINGS = "settings"
_BATTLE_MODE_PAGE_COMBAT = "combat_settings"
_BATTLE_MODE_PAGE_WORLD = "world"
_BATTLE_MODE_PAGE_TRAINING = "training_panel"


def _compact_ocr_name(value):
    return "".join(str(value or "").split())


def _battle_mode_label(value):
    key = _compact_ocr_name(value)
    return _BATTLE_MODE_ALIASES.get(key) or _BATTLE_MODE_ALIASES.get(key.lower())


def _battle_mode_page_kind(names):
    """Classify the small set of pages needed to change 操作模式."""
    compact = [_compact_ocr_name(name) for name in names or ()]
    if any("操作模式" in name for name in compact):
        return _BATTLE_MODE_PAGE_COMBAT
    if any("城中大事" in name for name in compact) and any(
        ("待办事项" in name or "脱离卡死" in name) for name in compact
    ):
        return _BATTLE_MODE_PAGE_MENU
    if any("待办事项" in name for name in compact) and any(
        ("历练" in name or "城中漫游" in name or "培养还需获取资源" in name)
        for name in compact
    ):
        return _BATTLE_MODE_PAGE_TRAINING
    if any("设置" in name for name in compact) and any(
        token in name
        for name in compact
        for token in ("图像", "战斗", "操作模式", "辅助化解", "进攻辅助")
    ):
        return _BATTLE_MODE_PAGE_SETTINGS
    if "H" in compact or any("功能轮盘" in name for name in compact):
        return _BATTLE_MODE_PAGE_WORLD
    return "unknown"


def _ocr_box_center(box):
    return (
        float(getattr(box, "x", 0) or 0)
        + float(getattr(box, "width", 0) or 0) / 2.0,
        float(getattr(box, "y", 0) or 0)
        + float(getattr(box, "height", 0) or 0) / 2.0,
    )


def _battle_mode_row_y(pairs):
    for name, box in pairs or ():
        if name == "操作模式":
            return _ocr_box_center(box)[1]
    return None


def _battle_mode_row_value(pairs, row_y):
    labels = set()
    for name, box in pairs or ():
        if name not in _BATTLE_MODE_OPTIONS:
            continue
        x, y = _ocr_box_center(box)
        if x >= 1150.0 and abs(y - row_y) <= 55.0:
            labels.add(name)
    return next(iter(labels)) if len(labels) == 1 else None


def _battle_mode_options_below(pairs, row_y):
    options = {}
    for name, box in pairs or ():
        if name not in _BATTLE_MODE_OPTIONS:
            continue
        x, y = _ocr_box_center(box)
        if x >= 1150.0 and row_y + 40.0 <= y <= row_y + 260.0:
            options[name] = box
    return options


def _assist_prompt_confirm_box(boxes):
    """Return the unique 确认 button of the game's 辅助化解 consent dialog."""
    rows = []
    for box in boxes or []:
        name = "".join(str(getattr(box, "name", "") or "").split())
        if name:
            rows.append((name, box))
    names = [name for name, _ in rows]
    if "取消" not in names:
        return None
    if not any("辅助化解" in name for name in names):
        return None
    confirms = [box for name, box in rows if name == "确认"]
    return confirms[0] if len(confirms) == 1 else None


_CARDGAME_DIFFICULTY_ROWS_1280 = (99, 172, 246, 319, 392, 465, 539, 613)
_CARDGAME_ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII")


def _highest_unlocked_difficulty_index(frame):
    """Return the highest unlocked Redvine difficulty row (0-based), or None."""
    try:
        import cv2
    except Exception:
        return None
    template_path = (
        Path(__file__).resolve().parent
        / "assets"
        / "cardgame_difficulty_lock.png"
    )
    template = cv2.imread(str(template_path), cv2.IMREAD_GRAYSCALE)
    if template is None:
        return None
    # The lock icons are on a fixed 1280x720 reference layout.  Locks score
    # above 0.75 in practice; check marks/current selection score below 0.5.
    small = cv2.resize(frame, (1280, 720), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    locked = []
    for index, top in enumerate(_CARDGAME_DIFFICULTY_ROWS_1280):
        y0 = max(0, top - 12)
        y1 = min(720, top + 50)
        band = gray[y0:y1, 45:120]
        if band.shape[0] < template.shape[0] or band.shape[1] < template.shape[1]:
            locked.append(index)
            continue
        score = float(cv2.matchTemplate(
            band, template, cv2.TM_CCOEFF_NORMED,
        ).max())
        if score >= 0.65:
            locked.append(index)
    if not locked:
        return len(_CARDGAME_DIFFICULTY_ROWS_1280) - 1
    return max(0, min(locked) - 1)


def _select_highest_difficulty(task):
    """Click the highest unlocked difficulty on the level-selection page."""
    try:
        frame = task.session.screen()
    except Exception:
        return False
    try:
        index = _highest_unlocked_difficulty_index(frame)
    except Exception:
        return False
    if index is None:
        return False
    height, width = frame.shape[:2]
    x = int(width * (108 / 1280.0))
    y = int(height * ((_CARDGAME_DIFFICULTY_ROWS_1280[index] + 18) / 720.0))
    task._log("选择最高可用难度", _CARDGAME_ROMAN[index])
    task._campaign_click(x, y, 2)
    return True


# OK-SPA v0.15.8's opponent ROI starts at x=1803, but the game draws a
# six-digit target such as "120000" from x~1786.  The old box OCRs the visible
# part as "20000", so the pilot thinks the target is already reached and stops
# with "分数异常（我方>=对方但没出胜利画面）" on 红藤尽头 (live 2026-12-30,
# round 18/24).  The "对方：" label ends at x~1781, so 1784 includes the leading
# digit without pulling the label into the box.  Verified with OK-SPA's own
# onnxocr on that failure frame: old box -> 20000, widened box -> 120000.
_CARDGAME_OPP_BOX_V0158 = (1803, 137, 1900, 177)
_CARDGAME_OPP_BOX_WITH_LEADING_DIGIT = (1784, 137, 1900, 177)


def _widen_cardgame_opponent_box(box):
    """Return the widened opponent-score ROI only for the known upstream box.

    Unknown layouts are returned unchanged so a future OK-SPA update is not
    silently patched against different coordinates.
    """
    if tuple(box) == _CARDGAME_OPP_BOX_V0158:
        return _CARDGAME_OPP_BOX_WITH_LEADING_DIGIT
    return box


def _enable_cardgame_score_roi(runner, pilot):
    """Apply the wider opponent ROI to both copies of ``OPP_BOX``.

    ``pilot.py`` imports ``OPP_BOX`` by value from ``runner.py``, so patching
    only the runner would leave the pilot reading with the old box.  Return
    True only when the known upstream box was found and replaced.
    """
    current = getattr(runner, "OPP_BOX", None)
    if current is None:
        return False
    widened = _widen_cardgame_opponent_box(current)
    if widened == current:
        return False
    runner.OPP_BOX = widened
    if getattr(pilot, "OPP_BOX", None) is not None:
        pilot.OPP_BOX = widened
    return True


def _cardgame_btn_compat(lines, name, finder):
    """Resolve upstream button names, accepting 跳过并退出 as 跳过.

    Game 1.0.0.36's success result page labels the skip button
    "跳过并退出", while upstream ``_btn(ls, "跳过")`` is an exact whole-text
    match.  Without this alias the success page has no "跳过" button and is
    classified as a loss, so the runner clicks "重新挑战" after claiming and
    restarts the same character forever instead of returning to the
    character page.
    """
    hit = finder(lines, name)
    if hit is None and name == "跳过":
        hit = finder(lines, "跳过并退出")
    return hit


def _cardgame_result_is_success(text):
    """True for the success result page; the loss page says 竞秘失败."""
    return "竞秘成功" in text and "失败" not in text


def _cardgame_done_pattern():
    """Match a cleared character page: ``已通关N/N`` for any equal N.

    Upstream v0.15.8 only accepts ``已通.?3[/／]3``.  Game 1.0.0.36 shows
    ``已通关8/8`` once all eight difficulties of the current character are
    cleared, so the old 3/3-only regex never treats that page as done and
    the campaign keeps clicking "挑战" instead of the right arrow.  Accept
    any equal N/N (legacy 3/3, live 8/8) while rejecting partial progress.
    """
    return re.compile(r"已通关?\s*(\d{1,2})\s*[/／]\s*\1(?!\d)")


def _cardgame_difficulty(text, original):
    """Prefer the displayed level. Room names repeat across character campaigns."""
    normalized = unicodedata.normalize("NFKC", str(text))
    match = re.search(r"难度\s*:?\s*([1-8])(?![0-9A-Za-z])", normalized)
    if match:
        return int(match[1])
    return original(normalized)


def _idle_reward_reader(original):
    def read_reward(frame, read_words, *, two_buttons=False, **options):
        # v1.0.11 uses 获得道具 as the paid marker, but the pending chest
        # also has that heading. Use the same frame and button ROI as upstream.
        dx = -93 if two_buttons else 0
        button = (1228 + dx, 958, 1346 + dx, 1012)
        cache = {}

        def words(region):
            if region not in cache:
                cache[region] = read_words(region)
            result = cache[region]
            if (region == (864, 372, 1054, 450)
                    and "获得道具" in "".join(result)
                    and "".join(words(button)) == "领取奖励"):
                # Route to the native ready parser, which still requires
                # balance, cost, 1/1, 空闲行程, amount and the claim button.
                return ()
            return result

        return original(frame, words, two_buttons=two_buttons, **options)

    return read_reward


_CARDGAME_CAPTURE_MISS = "未捕获到游戏画面，已停止"
_CARDGAME_CAPTURE_RETRY_SECONDS = 18.0


def _retry_cardgame_screen(screen, *, log, sleep, clock,
                           retry_seconds=_CARDGAME_CAPTURE_RETRY_SECONDS):
    """Retry only a transient missed capture in the card-game session.

    On 2027-01-01 10:21:56 OK-SPA logged a WGC GPU readback timeout with a
    0.5 s backend retry while the card-game task's 6 s frame wait returned
    None.  Upstream ``ForegroundSession.screen()`` raises
    ``未捕获到游戏画面，已停止`` immediately; ``CardGameRunner`` treats the
    word 停止 as a stop word and aborts, although the next screenshot shows
    a healthy battle.  Retry this exact error for a bounded window (18 s).
    Any other error propagates immediately; this helper sends no input.
    """
    first = None
    deadline = None
    while True:
        try:
            frame = screen()
        except Exception as exc:
            if str(exc) != _CARDGAME_CAPTURE_MISS:
                raise
            now = clock()
            if first is None:
                first = exc
                deadline = now + retry_seconds
                try:
                    log("画面捕获暂时失败，等待重试")
                except Exception:
                    pass
            elif now >= deadline:
                raise first
            sleep(0.25)
            if clock() >= deadline:
                raise first
            continue
        if first is not None:
            try:
                log("画面捕获已恢复")
            except Exception:
                pass
        return frame


_CARDGAME_BUTTON_ROI = (450, 630, 1500, 760)
_CARDGAME_BUTTON_KEYS = ("弃牌", "出牌")


def _append_cardgame_button_ocr(session, frame, lines):
    """Add a disabled-button count that full-frame OCR omitted.

    On 2027-01-01 11:17:09 the discard succeeded and the button became the
    dimmed ``弃牌(0)``; full-frame OCR dropped that line entirely, so
    ``pilot.settle_action`` never saw the count reach its target 0 and kept
    waiting.  OCR the button strip only when a battle frame already has
    回合/出牌/弃牌/火漆 markers and one of the two count labels lacks a
    digit.  Appended coordinates are restored to the full 1920x1080 frame.
    No input is sent; all other OCR results are unchanged.
    """
    shape = getattr(frame, "shape", None)
    if shape is None or len(shape) < 2 or tuple(shape[:2]) != (1080, 1920):
        return lines
    text = "|".join(str(line.get("t", "")) for line in lines)
    if ("回合" not in text
            or not any(key in text for key in ("出牌", "弃牌", "火漆"))):
        return lines
    missing = [
        key for key in _CARDGAME_BUTTON_KEYS
        if not any(
            key in str(line.get("t", ""))
            and re.search(r"\d", str(line.get("t", "")))
            for line in lines
        )
    ]
    if not missing:
        return lines
    x1, y1, x2, y2 = _CARDGAME_BUTTON_ROI
    try:
        boxes = session.task.ocr(frame=frame[y1:y2, x1:x2].copy()) or ()
    except Exception:
        return lines
    out = list(lines)
    found = set()
    for box in boxes:
        name = re.sub(r"\s+", "", str(getattr(box, "name", "") or ""))
        if not name or "UID" in name.upper() or not re.search(r"\d", name):
            continue
        key = next((k for k in missing if name.startswith(k)), None)
        if key is None or key in found:
            continue
        x = int(round(float(getattr(box, "x", 0)))) + x1
        y = int(round(float(getattr(box, "y", 0)))) + y1
        width = float(getattr(box, "width", 0) or 0)
        height = float(getattr(box, "height", 0) or 0)
        out.append({
            "t": name, "x": x, "y": y,
            "cx": int(round(x + width / 2)),
            "cy": int(round(y + height / 2)),
        })
        found.add(key)
    if found:
        try:
            session.log(
                "全屏 OCR 漏读按钮计数，按钮区补读：" + "、".join(sorted(found))
            )
        except Exception:
            pass
        return out
    return lines


def _install_cardgame_policy():
    """Add resume + highest-difficulty handling on top of OK-SPA's runner.

    The upstream runner only handles a clean level-selection page and always
    starts the currently selected difficulty.  The added wrapper:

    * widens the opponent-score ROI so a six-digit target is not clipped;
    * cancels the "结算奖励并重置进度" prompt;
    * clicks "继续游戏" when a previous run was left in progress;
    * explicitly clicks the highest unlocked difficulty before starting a new
      run;
    * treats the success page's "跳过并退出" button as upstream "跳过" and
      keeps the result marked as a win, so claiming rewards is followed by
      "退出" rather than "重新挑战";
    * recognises the current game's "已通关8/8" character page (and legacy
      3/3) as done so the campaign actually switches characters;
    * retries a transient missed frame (WGC GPU readback timeout) for up to
      18 s instead of treating one empty frame as a terminal stop;
    * supplements full-frame OCR with a targeted button-strip OCR when a
      disabled ``弃牌(0)``/``出牌(0)`` label is missing.
    """
    from src.cardgame import adapter as cg_adapter
    from src.cardgame import pilot as cg_pilot
    from src.cardgame import runner as cg
    import re

    if getattr(cg.CardGameRunner, "_mga_policy_installed", False):
        return
    _enable_cardgame_score_roi(cg, cg_pilot)
    if not getattr(cg_adapter, "_mga_capture_retry_installed", False):
        _original_card_screen = cg_adapter.CardSession.screen

        def _card_screen_with_capture_retry(self):
            return _retry_cardgame_screen(
                lambda: _original_card_screen(self),
                log=self.log,
                sleep=self.sleep,
                clock=time.monotonic,
            )

        cg_adapter.CardSession.screen = _card_screen_with_capture_retry
        cg_adapter._mga_capture_retry_installed = True
    if not getattr(cg_adapter, "_mga_button_ocr_patch", False):
        _original_card_ocr = cg_adapter.CardSession.ocr

        def _card_ocr_with_button_fallback(self, frame):
            lines = _original_card_ocr(self, frame)
            return _append_cardgame_button_ocr(self, frame, lines)

        cg_adapter.CardSession.ocr = _card_ocr_with_button_fallback
        cg_adapter._mga_button_ocr_patch = True
    if hasattr(cg.CardGameRunner, "_select_difficulty"):
        # New runners own resume, progress, verified clicks and receipts.
        # The legacy wrapper calls _campaign_click without its required action.
        original_selected = cg._selected_difficulty
        cg._selected_difficulty = lambda text: _cardgame_difficulty(text, original_selected)
        cg.CardGameRunner._mga_policy_installed = True
        return
    original_btn = cg._btn
    cg._btn = lambda lines, name: _cardgame_btn_compat(lines, name, original_btn)
    cg._DONE_RE = _cardgame_done_pattern()
    original_body = cg.CardGameRunner._campaign_body

    def patched_campaign_body(self, state):
        ls = self._look()
        t = cg._text(ls)
        if "将结算奖励并重置进度" in t:
            cancel = cg._btn(ls, "取消")
            if not cancel:
                raise cg._Stop("未识别取消，不重置当前红藤对局")
            self._log("取消重置进度，继续当前对局")
            self._campaign_click(cancel["cx"], cancel["cy"], 2)
            return None
        continue_button = cg._btn(ls, "继续游戏")
        if continue_button:
            self._log("继续未完成的红藤对局")
            self._campaign_click(continue_button["cx"], continue_button["cy"], 4)
            return None
        if "开始竞秘" in t:
            selected = _select_highest_difficulty(self)
            state["tried"] = False
            state["last"] = None
            self._new_run()
            self._log("开新局", "最高可用难度" if selected else "当前难度")
            self._campaign_click(*cg.FIX["开始竞秘"], 6)
            return None
        if _cardgame_result_is_success(t):
            if state.get("last") != "win":
                self._log("识别竞秘成功，领奖后退出")
            state["last"] = "win"
        return original_body(self, state)

    def patched_pilot_run(self):
        """Play a match, including continuing a resumed Scarlet Finale run.

        Upstream stops the pilot whenever the OCR text contains "红藤尽头",
        which also happens during the bonus 15/24-24/24 rounds (the label is
        part of the round UI).  Keep the safety stops for real settlement,
        reward and refill pages, but do not mistake those bonus rounds for a
        settlement page.
        """
        st = self.st
        idle = self.session.now()
        t = ""
        while self.session.now() - idle < self.pilot_idle_timeout:
            ls = self._look()
            t = cg._text(ls)
            if "购买铁币" in t or "补充" in t or "行程不足" in t:
                cancel = next(
                    (line for line in ls if str(line.get("t", "")).strip() == "取消"),
                    None,
                )
                if cancel:
                    self._click(cancel["cx"], cancel["cy"])
                self._log("停止，补充提示")
                return "idle"
            if any(
                word in t
                for word in ("竞秘失败", "领取奖励", "重新挑战", "结算")
            ):
                self._log("停止，结算", t[:250])
                return "idle"
            if "点击任意处继续" in t or "点击空白处继续" in t:
                # Game 1.0.0.36 puts a dim tutorial/notice overlay over the
                # table ("点击此处可以观察竞秘者").  Its OCR still contains
                # "出牌/弃牌/回合", so playing the hand or reading the dimmed
                # cards fails.  Dismiss the prompt first, then re-read.
                self._log("关闭全屏提示，继续")
                self._click(*cg.FIX["继续"], 1.4)
            elif "桌边服务" in t and "下一回合" in t:
                if not self._shop(ls):
                    return "idle"
                self._click(*cg.SHOP_NEXT, 1.3)
            elif "回合开始" in t and "对手得分" in t:
                match = re.search(r"回合(\d+/\d+)", t)
                if match:
                    st["banner"] = match[1]
                self._click(960, 300, 0.9)
            elif "剩余出牌次数" in t or (
                "胜利奖励" in t and "秘密线索" in t
            ):
                for knower in st.get("knowers", []):
                    if (
                        knower.get("name") == "苦修"
                        and st.get("disc", 0) >= 3
                    ):
                        knower["mult"] = round(
                            knower.get("mult", 1) + 0.3, 2,
                        )
                self._save_state()
                self._log("胜利", st.get("cur_round"))
                self._click(960, 250, 1.0)
            elif (
                ("出牌" in t or "弃牌" in t)
                and ("对方" in t or "火漆" in t)
                and "回合" in t
            ):
                status, _ = self._status(ls)
                self._pilot_hand(ls, status)
            else:
                self._sleep(0.55)
                continue
            idle = self.session.now()
        self._log("停止，无法确认界面", t[:300])
        return "idle"

    cg.CardGameRunner._campaign_body = patched_campaign_body
    cg.CardGameRunner._pilot_run = patched_pilot_run
    cg.CardGameRunner._mga_policy_installed = True


def _install_estate_policy():
    """Accept the current game's actual post-claim balance as the receipt.

    Game 1.0.0.36 credits the previewed income but immediately restarts
    accumulation: the button still says "当前可领取", the amounts show the
    newly accrued small values and no cooldown timer appears.  Upstream's
    fail-closed rule only accepts a zero amount plus a visible cooldown, so the
    receipt is never confirmed even though the wallet was credited.

    Keep the upstream exact/one-extra checks; add a narrow fallback that
    requires the wallet to have grown by (at least) both previewed amounts on
    a stable estate page with the same production rate.  Small excess comes
    from OCR/rounding or the few seconds between preview and click.
    """
    from src.estate import (
        CITY, ESC, ESTATE, HOME, MENU, UNKNOWN, EstateAction, EstateReading,
        EstateRun, EstateView, delta,
    )

    if getattr(EstateRun, "_mga_policy_installed", False):
        return

    original_verify = EstateRun._verify

    def patched_verify(self, reading, prev, now):
        action = original_verify(self, reading, prev, now)
        if action is not None or self.finished:
            return action
        view = reading.view
        old = self.before
        if old is None or old.page != ESTATE or view.page != ESTATE:
            return None
        if view.conflict or view.rate != old.rate:
            return None
        change = delta(old, view)
        if None in change or None in old.amount or None in view.balance:
            return None
        for change_value, amount, rate in zip(change, old.amount, old.rate):
            if amount <= 0 or change_value < amount:
                return None
            # Allow a few seconds' worth of accrual or an OCR ±1.
            tolerance = max(5, int((rate or 0) * 0.15 + 0.999))
            if change_value > amount + tolerance:
                return None
        self.notes.append(
            "Ordinary income "
            + " / ".join(f"{v:,}" for v in old.amount)
            + " credited; balance "
            + " / ".join(f"{v:,}" for v in old.balance)
            + " -> "
            + " / ".join(f"{v:,}" for v in view.balance)
            + "; game resumed accruing immediately (no cooldown shown)."
        )
        self.pending = None
        self.after = view
        self.confirmed = True
        self.outcome = "verified"
        return self._leave(now)

    EstateRun._verify = patched_verify

    original_recover = EstateRun._recover

    def patched_recover(self, reading, now):
        action = original_recover(self, reading, now)
        if action is not None:
            return action
        if self.finished:
            return None
        if not self.returning and self.expected != MENU:
            return None
        if self.returning and self.expected not in (CITY, MENU, HOME):
            return None
        if self.expected == HOME and reading.view.page == MENU:
            # The last Esc from the pause menu can be ignored while the menu
            # is still opening.  The next frame is then still MENU although
            # the state machine is waiting for HOME.  Resend Esc immediately
            # instead of letting the loading budget expire.
            self._mga_return_retry_at = None
            return self._send(EstateAction("key", ESC, source=MENU))
        # An Esc from HOME into the pause menu can also be lost (most often
        # just after training returns to the world).  Upstream's EstateRun
        # then waits for MENU for 60 seconds without sending another key.
        # Retry a blind Esc every few seconds for the initial HOME→MENU
        # transition as well.  While returning, the same retry covers a lost
        # Esc during the city/menu transitions.
        next_at = getattr(self, "_mga_return_retry_at", None)
        if next_at is None or getattr(self, "_mga_return_expected", None) != self.expected:
            self._mga_return_retry_at = now + self.recover_after
            self._mga_return_expected = self.expected
            return None
        if now < next_at:
            return None
        self._mga_return_retry_at = now + self.recover_after
        return self._send(EstateAction("key", ESC, source=UNKNOWN))

    EstateRun._recover = patched_recover

    from src.estate_reader import EstateReader

    if not getattr(EstateReader, "_mga_hud_home_installed", False):
        original_read_client = EstateReader._read_client

        def patched_read_client(self, image):
            reading = original_read_client(self, image)
            if reading.view.page != UNKNOWN or reading.reason != "page_unrecognized":
                return reading
            # HOME used to require both the top-left H and a top-right
            # Esc/Alt keycap.  After the 12-24 client update OCR here (like
            # the startup HUD check) often reads only H although the world
            # HUD is visibly on screen.  Accept that same standalone anchor.
            hud = self._scan(image, 20, 10, 380, 230)
            if "H" in self._names(hud):
                return EstateReading(EstateView(HOME))
            return reading

        EstateReader._read_client = patched_read_client
        EstateReader._mga_hud_home_installed = True

    from src.tasks.AutoEstateTask import AutoEstateTask

    from src.daily_rewards import DailyRewardsRunner, PASS, RewardsError, gray

    if not getattr(DailyRewardsRunner, "_mga_menu_wait_installed", False):
        def patched_menu(self, key):
            """Open the Esc menu without blindly re-toggling it during animation.

            Upstream sends Esc while the world HUD is visible and retries after
            only .6s if the menu is not recognised.  The menu opening animation
            can still show the old world frame at that moment, so a second Esc
            closes the menu again and the loop never gets to click the target.
            Wait up to 3 seconds for the menu/point to materialise after each
            Esc from the world, then retry from fresh observations.
            """
            for _ in range(5):
                image = self._capture()
                g = gray(image)
                point = self.reader.menu_point(g, key)
                if point:
                    self._click(*point)
                    self._wait(.45)
                    return
                if self.reader.is_menu(g):
                    raise RewardsError(
                        "The game menu is open but the target entry was not found.",
                        code="menu",
                    )
                if self._is_world(image):
                    self._press("esc")
                    for _ in range(12):
                        self._wait(.25)
                        img = self._capture()
                        gg = gray(img)
                        point = self.reader.menu_point(gg, key)
                        if point:
                            self._click(*point)
                            self._wait(.45)
                            return
                        if self.reader.scene(img) == "got":
                            self._dismiss_got()
                            break
                    continue
                if self.reader.scene(image) == "got":
                    self._dismiss_got()
                    continue
                self._press("esc")
                self._wait(.55)
            raise RewardsError(
                "The game menu did not show the target entry.", code="menu"
            )

        DailyRewardsRunner._menu = patched_menu
        DailyRewardsRunner._mga_menu_wait_installed = True

    if not getattr(DailyRewardsRunner, "_mga_pass_receipt_patch", False):
        def patched_pass_finish(self, tab):
            """Confirm a 侦探行令 one-click claim without clicking it again.

            Upstream reads the page once after the claim: if it already looks
            like the pass tab it waits up to 5 seconds for the red dot to
            disappear, without looking for a settlement overlay that arrives
            later.  Two things can hide the receipt on a slow RDP session:

            * the "行录等级提升" level-up banner (``pass_up``) can appear after
              the click has been processed, i.e. after the initial tab read;
            * ``RewardsReader.scene`` checks the pass tab header before
              ``pass_up``, so a banner drawn over a still readable header is
              reported as the tab instead of ``pass_up`` and is never
              dismissed.

            Keep the fail-closed rule (never press 一键收取 twice), but keep
            reading the full scene during the receipt window, dismiss late
            已获得 / 等级提升 overlays, and allow more time for the red dot to
            clear.
            """
            start = self._clock()
            deadline = start + 12.0
            hard_deadline = start + 30.0
            confirmed = 0
            dismissals = 0
            tpl = getattr(self.reader, "tpl", None)
            while self._clock() < deadline:
                image = self._capture()
                state = self.reader.scene(image)
                if state not in ("got", "pass_up") and tpl is not None:
                    if tpl.visible(gray(image), "pass_up", .79):
                        state = "pass_up"
                if state == "got":
                    self.session.log(
                        "侦探行令 · 已获得提示延迟出现，关闭后继续核对领取状态。"
                    )
                    self._dismiss_got()
                    confirmed = 0
                    dismissals += 1
                    if dismissals >= 6:
                        raise RewardsError(
                            "侦探行令 settlement did not finish after dismissing "
                            "已获得 repeatedly.",
                            code="pass",
                        )
                    deadline = max(
                        deadline, min(hard_deadline, self._clock() + 5.0)
                    )
                    continue
                if state == "pass_up":
                    self.session.log(
                        "侦探行令 · 检测到「行录等级提升」提示，处理后继续核对领取状态。"
                    )
                    self._wait(1.2)
                    next_image = self._capture()
                    still_up = self.reader.scene(next_image) == "pass_up"
                    if not still_up and tpl is not None:
                        still_up = tpl.visible(
                            gray(next_image), "pass_up", .79
                        )
                    if still_up:
                        self._click(640, 555)
                    confirmed = 0
                    dismissals += 1
                    if dismissals >= 6:
                        raise RewardsError(
                            "侦探行令 settlement did not finish after dismissing "
                            "the level-up overlay repeatedly.",
                            code="pass",
                        )
                    deadline = max(
                        deadline, min(hard_deadline, self._clock() + 5.0)
                    )
                    continue
                if state == tab:
                    if self.reader.pass_reward(image, tab) == ():
                        confirmed += 1
                        if confirmed >= 2:
                            self.report.claim_confirmed = True
                            return
                    else:
                        confirmed = 0
                elif state in PASS:
                    if tab != "pass_tasks":
                        raise RewardsError(
                            "行录 page changed unexpectedly; check it manually.",
                            code="pass",
                        )
                    self.report.claim_confirmed = True
                    return
                else:
                    confirmed = 0
                self._wait(self.poll)
            raise RewardsError(
                "侦探行令 reward state did not refresh; not clicking again.",
                code="pass",
            )

        DailyRewardsRunner._pass_finish = patched_pass_finish
        DailyRewardsRunner._mga_pass_receipt_patch = True

    if not getattr(AutoEstateTask, "_mga_return_delay", False):
        original_send = AutoEstateTask._send

        def patched_send(self, action):
            original_send(self, action)
            # The game ignores a quick second Esc while the city/menu screen
            # is still transitioning.  Give each return step a little time to
            # settle before the state machine sends the next one.
            if action.kind == "key" and action.source in (CITY, MENU, UNKNOWN):
                self.sleep(1.5)

        AutoEstateTask._send = patched_send
        AutoEstateTask._mga_return_delay = True

    EstateRun._mga_policy_installed = True


def _install_start_task():
    """Register the lifecycle task that clicks the login screen and waits."""
    from ok.task.exceptions import TaskDisabledException
    from src.game_focus import focus_game_window
    from src.tasks.AutoLoginTask import LOGIN_CLICK_POINT, LOGIN_TEMPLATE
    from src.tasks.MyBaseTask import MyBaseTask
    from src.tasks.foreground import ForegroundGuard

    class SpStartTask(ForegroundGuard, MyBaseTask):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.name = "打开白银之城"
            self.description = (
                "恢复或启动游戏窗口，点击登录画面并等待进入游戏（简体中文、16:9）。"
                "如有小月卡奖励页，会先领取并关闭奖励展示页。"
            )
            self.default_config.update({"Enter Redvine": False})
            self.config_description.update({
                "Enter Redvine": "启动并登录游戏后，自动进入红藤秘弈界面。",
            })

        def _find_text(self, texts, timeout=0.0, threshold=0.4, region=None):
            deadline = time.monotonic() + timeout
            while True:
                if self.exit_is_set():
                    raise TaskDisabledException()
                # OK-SPA 3.x keeps the last frame in executor.frame; OCR alone
                # does not advance it.  Long-running wait loops (outside the
                # normal task dispatcher) must refresh explicitly.
                try:
                    self.next_frame()
                except TaskDisabledException:
                    raise
                except Exception:
                    pass
                kwargs = {}
                if region is not None:
                    kwargs = dict(
                        x=region[0], y=region[1],
                        to_x=region[2], to_y=region[3],
                    )
                try:
                    boxes = self.ocr(
                        match=list(texts), threshold=threshold, **kwargs,
                    ) or []
                except TaskDisabledException:
                    raise
                except Exception:
                    boxes = []
                if boxes:
                    return boxes[0]
                if time.monotonic() >= deadline:
                    return None
                self.sleep(0.8)

        def _click_text(self, labels, timeout, after=1.0, threshold=0.4):
            box = self._find_text(labels, timeout=timeout, threshold=threshold)
            if box is None:
                raise RuntimeError(
                    "红藤卡牌入口导航超时：未找到「" + "/".join(labels) + "」。"
                )
            self.click_box(box, after_sleep=after)
            self.log_info("已点击「" + str(getattr(box, "name", labels[0])) + "」。", notify=False)

        def _cardgame_visible(self, timeout=0.0):
            return self._find_text(["挑战"], timeout=timeout, threshold=0.5) is not None

        def _redvine_screen_ready(self):
            """True when the game is already on a Redvine screen (fresh or saved run)."""
            markers = [
                "继续游戏", "关卡选择", "开始竞秘", "领取奖励",
                "红藤尽头", "竞秘成功", "竞秘失败", "出牌", "弃牌", "挑战",
            ]
            box = self._find_text(markers, timeout=0.0, threshold=0.45)
            if box is None:
                return False
            # "挑战" is a generic word; only treat it as the card-game page
            # when the Redvine heading is also visible.
            if "挑战" in str(getattr(box, "name", "")):
                return self._find_text(["红藤秘弈"], timeout=0.0, threshold=0.45) is not None
            return True

        def _handle_update_restart(self):
            """Click the game's post-update confirmation and ask for a retry.

            After downloading a patch the game shows
            "更新已完成，请重新启动游戏".  A quick-launched instance cannot
            self-restart, so we confirm the dialog, make sure the old process
            is gone, and fail this step; the flow's retry then launches the
            updated game from scratch.
            """
            try:
                prompt = self.ocr(
                    x=0.15, y=0.28, to_x=0.85, to_y=0.72,
                    # OK-SPA string matches are exact box equality.  The game
                    # renders the whole sentence in one box, so use a regex to
                    # match it regardless of surrounding punctuation.
                    match=[re.compile(r"重新启动游戏|更新已完成")],
                    threshold=0.5,
                ) or []
            except TaskDisabledException:
                raise
            except Exception:
                prompt = []
            if not prompt:
                return False
            self.log_info("检测到游戏更新提示，确认后重启。", notify=False)
            confirms = []
            try:
                confirms = self.ocr(
                    x=0.3, y=0.5, to_x=0.7, to_y=0.8,
                    match=["确认"], threshold=0.5,
                ) or []
            except TaskDisabledException:
                raise
            except Exception:
                confirms = []
            if confirms:
                self.click_box(confirms[0], after_sleep=0.5)
            else:
                self.click_relative(0.5, 0.66, after_sleep=0.5)
            self._wait_for_game_exit()
            raise RuntimeError(
                "游戏更新已完成并确认退出，等待流程重启游戏后继续。"
            )

        def _wait_for_game_exit(self, timeout=25.0):
            try:
                from nte_session import process_session_id
                from sp_session import close_game, game_processes
            except Exception:
                self.sleep(3)
                return
            try:
                session_id = process_session_id(os.getpid())
            except Exception:
                self.sleep(3)
                return
            deadline = time.monotonic() + timeout
            games = []
            while time.monotonic() < deadline:
                if self.exit_is_set():
                    raise TaskDisabledException()
                try:
                    games = game_processes(session_id)
                except Exception:
                    games = []
                if not games:
                    return
                self.sleep(0.5)
            # Last resort: the game ignored the confirmation.  Do not let the
            # flow retry see a stale process and mistake it for a running game.
            try:
                for game in games:
                    close_game(session_id, game)
            except Exception:
                pass

        def _enter_redvine(self):
            # A resumed game may already be on the opponent page.
            if self._cardgame_visible() or self._redvine_screen_ready():
                self.log_info("检测到红藤界面，直接交给红藤任务继续。", notify=False)
                return
            self.log_info("开始自动进入红藤秘弈。", notify=False)
            self._wait_world_hud(240)
            menu_open = False
            for _attempt in range(4):
                if self._find_text(["城中大事"], timeout=0.0, threshold=0.5) is not None:
                    menu_open = True
                    break
                focus_game_window()
                self.send_key("esc", after_sleep=1.0)
                if self._find_text(["城中大事"], timeout=5.0, threshold=0.5) is not None:
                    menu_open = True
                    break
                self.log_info("未确认主菜单，重试 Esc。", notify=False)
            if not menu_open:
                raise RuntimeError("红藤卡牌入口导航超时：Esc 后未找到主菜单「城中大事」。")
            self._click_text(["城中动向"], timeout=15, after=1.0)
            self._click_text(["万能事务"], timeout=35, after=1.5)
            self._click_text(["红藤秘弈"], timeout=20, after=1.2)
            self._click_text(["快速移动"], timeout=20, after=2.0)
            self._wait_world_hud(90)
            self.sleep(1.5)
            for _attempt in range(4):
                focus_game_window()
                self.send_key_down("w", after_sleep=0)
                self.sleep(0.8)
                self.send_key_up("w", after_sleep=0.2)
                self.send_key("f", after_sleep=2.0)
                if self._cardgame_visible(timeout=4.0):
                    return
            raise RuntimeError("快速移动后未能通过 F 键打开红藤秘弈桌面。")

        def _finish(self, message, enter_redvine):
            if enter_redvine:
                self._enter_redvine()
                self.info_set("Task Result", "已登录并进入红藤秘弈。")
            else:
                # A login screen can vanish well before the world HUD is
                # interactive (shader compilation / loading).  Starting the
                # daily task during that gap sends its first Esc at the wrong
                # moment and leaves it waiting on a MENU that never opens.
                # Only hand over after the main-world wheel is visible.
                self._wait_world_hud()
                self.info_set("Task Result", "已确认游戏主界面。")
            return True

        def _monthly_card_action(self, frame):
            """Return (kind, box) when a small-monthly-card reward page is confirmed."""
            try:
                boxes = self.ocr(threshold=0.45, frame=frame) or []
            except TaskDisabledException:
                raise
            except Exception:
                return None
            rows = []
            for box in boxes:
                name = "".join(str(getattr(box, "name", "") or "").split())
                if name:
                    rows.append((name, box))
            names = [name for name, _ in rows]
            # The post-claim reward page keeps the same artwork and
            # "剩余天数" as the claim page, so the footer is the discriminator.
            if not any("剩余天数" in name for name in names):
                return None
            if any(
                word in name
                for name in names
                for word in (
                    "购买", "支付", "充值", "续费", "订阅", "扣除", "消耗",
                    "兑换", "解锁", "重新挑战", "选择奖励", "放弃",
                )
            ):
                return None
            if any("点击空白处继续" in name for name in names):
                return None
            choices = [
                ("claim", [box for name, box in rows if "点击领取" in name]),
                ("close", [box for name, box in rows if "点击空白区域关闭" in name]),
            ]
            buttons = [(kind, hits) for kind, hits in choices if hits]
            if len(buttons) != 1 or len(buttons[0][1]) != 1:
                return None
            return buttons[0][0], buttons[0][1][0]

        def _wait_world_hud(self, timeout=240.0):
            deadline = time.monotonic() + timeout
            last_focus = 0.0
            last_log = 0.0
            world_since = None
            monthly_attempts = {"claim": 0, "close": 0}
            monthly_last_click = 0.0
            while time.monotonic() < deadline:
                if self.exit_is_set():
                    raise TaskDisabledException()
                now = time.monotonic()
                if now - last_focus >= 3:
                    focus_game_window()
                    last_focus = now
                self._handle_update_restart()
                frame = self.next_frame()
                if frame is not None:
                    card = self._monthly_card_action(frame)
                    if card is not None:
                        # A late card can arrive just as the HUD grace ends.
                        # Leave enough bounded time for claim + close retries.
                        deadline = max(deadline, time.monotonic() + 30.0)
                        kind, box = card
                        label = "点击领取" if kind == "claim" else "点击空白区域关闭"
                        if now - monthly_last_click >= 2.5:
                            if monthly_attempts[kind] >= 2:
                                if now - monthly_last_click >= 5.0:
                                    raise RuntimeError(
                                        "小月卡" + label + "页点击两次后仍在，"
                                        "已停止重复点击，请手动核对。"
                                    )
                            else:
                                self.click_box(box, after_sleep=0.5)
                                monthly_attempts[kind] += 1
                                monthly_last_click = time.monotonic()
                                world_since = None
                                self.info_set(
                                    "Task Result",
                                    "检测到小月卡奖励页，已点击" + label + "。",
                                )
                                self.log_info(
                                    "检测到小月卡奖励页，已点击" + label + "。",
                                    notify=False,
                                )
                                continue
                        self.sleep(0.8)
                        continue
                boxes = []
                if frame is not None:
                    try:
                        boxes = self.ocr(
                            match=["功能轮盘", "Alt", "H"],
                            threshold=0.35, frame=frame,
                        ) or []
                    except TaskDisabledException:
                        raise
                    except Exception:
                        boxes = []
                names = [str(getattr(box, "name", "")) for box in boxes]
                if now - last_log >= 5 and world_since is None:
                    shape = (
                        f"{frame.shape[1]}x{frame.shape[0]}"
                        if frame is not None else "None"
                    )
                    self.log_info(
                        "等待主界面 OCR: "
                        + (", ".join(names) or "无匹配")
                        + " frame=" + shape,
                        notify=False,
                    )
                    last_log = now
                # After the 12-24 client update OCR here often returns only
                # "H", although the screenshot still shows Alt and 功能轮盘.
                # H alone was observed on every world frame, so use it as a
                # standalone marker rather than requiring the full trio.
                hud = "H" in names or "功能轮盘" in names
                if hud and world_since is None:
                    # Match ok-sp's 8-second world grace: the login overlay or
                    # monthly card can arrive shortly after the HUD is readable.
                    world_since = time.monotonic()
                    deadline = max(deadline, world_since + 8.0)
                    self.log_info(
                        "已看到主界面，等待 8 秒确认没有迟到的月卡提示。",
                        notify=False,
                    )
                # A later OCR miss must not restart this grace period: once the
                # world HUD was seen, only an actual monthly-card click resets it.
                if world_since is not None and time.monotonic() - world_since >= 8.0:
                    self.sleep(1.5)
                    return
                self.sleep(0.8)
            raise RuntimeError(
                "登录后未检测到游戏主界面（功能轮盘），暂不能交给后续任务。"
            )

        def run(self):
            fresh = os.environ.get("SP_FRESH_LAUNCH") == "1"
            enter_redvine = bool(self.config.get("Enter Redvine", False))
            started_at = time.monotonic()
            clicked_at = 0.0
            title_clicked_at = 0.0
            saw_title = False
            absent_since = None
            focused_at = 0.0
            while True:
                if self.exit_is_set():
                    raise TaskDisabledException()
                now = time.monotonic()
                elapsed = now - started_at
                if elapsed > (480 if enter_redvine else 240):
                    raise RuntimeError("等待白银之城进入游戏超时，请检查登录、公告或更新界面。")
                self._handle_update_restart()
                if now - focused_at >= 3:
                    focus_game_window()
                    focused_at = now
                box = None
                try:
                    box = self.find_one(LOGIN_TEMPLATE, threshold=0.8)
                except TaskDisabledException:
                    raise
                except Exception:
                    box = None
                one_click = None
                if not box:
                    # Game 1.0.0.36+ shows a "一键登录" dialog after the
                    # top-right "登入" entry.  Its layout differs from the old
                    # login_title template, so click the OCR target directly.
                    try:
                        one_click = self._find_text(
                            ["一键登录"], timeout=0.0, threshold=0.5,
                        )
                    except TaskDisabledException:
                        raise
                    except Exception:
                        one_click = None
                if not box and not one_click and not clicked_at:
                    # The quick launcher can land on the game's title screen
                    # (top-right "登入"/"登录"), while LOGIN_TEMPLATE only
                    # matches the screen after entering the account login.
                    try:
                        title_boxes = self.ocr(
                            x=0.84, y=0.05, to_x=1.0, to_y=0.30,
                            match=["登入", "登录", "登錄"],
                            threshold=0.4,
                        ) or []
                    except TaskDisabledException:
                        raise
                    except Exception:
                        title_boxes = []
                    if title_boxes:
                        saw_title = True
                        if now - title_clicked_at >= 10 and self._is_foreground():
                            self.click_box(title_boxes[0], after_sleep=0.2)
                            title_clicked_at = time.monotonic()
                            self.info_set("Task Result", "已点击标题画面的登录入口。")
                            self.log_info("已点击标题画面的登录入口。", notify=False)
                        self.sleep(1)
                        continue
                if one_click is not None:
                    absent_since = None
                    if self._is_foreground() and (
                        not clicked_at or now - clicked_at >= 10
                    ):
                        self.click_box(one_click, after_sleep=0.1)
                        clicked_at = time.monotonic()
                        self.info_set("Task Result", "已点击一键登录，等待进入游戏。")
                        self.log_info("已点击一键登录，等待进入游戏。", notify=False)
                elif box:
                    absent_since = None
                    if self._is_foreground() and now - clicked_at >= 10:
                        self.click_relative(*LOGIN_CLICK_POINT, after_sleep=0.1)
                        clicked_at = time.monotonic()
                        self.info_set("Task Result", "已点击登录画面，等待进入游戏。")
                        self.log_info("已点击登录画面，等待进入游戏。", notify=False)
                elif clicked_at:
                    if absent_since is None:
                        absent_since = now
                    elif now - absent_since >= 20:
                        return self._finish("已通过登录画面并完成加载。", enter_redvine)
                elif saw_title or title_clicked_at:
                    # After entering from the title screen the game may spend
                    # a long time compiling shaders before it presents the
                    # CLICK TO START login screen.  Do not mistake that
                    # loading period for "already in game".
                    pass
                elif fresh and not saw_title:
                    # A freshly started game may still be on its splash/loading
                    # screens; give it time to present the login screen.
                    if elapsed >= 60:
                        return self._finish("未检测到登录画面，游戏已就绪。", enter_redvine)
                else:
                    if absent_since is None:
                        absent_since = now
                    elif now - absent_since >= 5:
                        return self._finish("未检测到登录画面，游戏已就绪。", enter_redvine)
                self.sleep(1)

    SpStartTask.__module__ = "__main__"
    globals()["SpStartTask"] = SpStartTask
    return SpStartTask


_TRAINING_DOUBLE_BADGE_V2_ROI = (585, 505, 690, 570)
_TRAINING_DOUBLE_BADGE_V2_ROIS = (
    _TRAINING_DOUBLE_BADGE_V2_ROI,
    (733, 505, 838, 570),
    (880, 505, 985, 570),
)
_TRAINING_REWARD_MARKER_KEYS = frozenset({
    "training_reward_side", "training_mark_close", "training_mark",
})
_TRAINING_GATE_WORDS_ROI = (641, 214, 1056, 464)
_TRAINING_GATE_DISTANCE_RE = re.compile(
    r"^\d+(?:\.\d+)?m$", re.IGNORECASE
)


def _augment_training_hit(hit):
    """Keep upstream hit() but also recognize the shifted 2x result badge.

    The 1.0.0.36 training result page can draw 双倍 badges lower than the
    2026-12-23 template ROI.  The old ``training_double`` hit only looks at
    (575, 410)-(687, 492).  Observed lower slots start at x=599 (2026-12-28,
    score 0.9166), x=747 and x=894 (2027-01-02, 资金筹集, scores 0.8859 and
    0.8737).  Probe each slot separately after the old ROI misses, so a wide
    match cannot trip hit()'s unique-template guard.  The caller only
    consults this after 历练成功 + 获得 + 退出历练 are already present.
    An ambiguous world reward marker is treated as not visible so the
    existing reward scanner may keep turning (within its own hard limit)
    instead of aborting the whole task.  No marker is chosen in that case.
    """

    def augmented(key, x1, y1, x2, y2, threshold=0.90):
        try:
            point = hit(key, x1, y1, x2, y2, threshold)
        except RuntimeError as exc:
            if (key in _TRAINING_REWARD_MARKER_KEYS
                    and str(exc) == f"视觉目标存在多个匹配：{key}"):
                # 2026-12-28 22:10: scene texture produced several weak
                # training_mark hits (about 0.55 on a 0.54 threshold) while
                # the reward scanner was turning.  Upstream hit() raises and
                # that aborts before the real marker comes into view.  Only
                # this ambiguity is downgraded to "not visible"; clicks and
                # walk decisions still require a unique, confirmed marker.
                point = None
            else:
                raise
        if point is not None:
            return point
        if key == "training_double":
            for roi in _TRAINING_DOUBLE_BADGE_V2_ROIS:
                point = hit(key, *roi, threshold)
                if point is not None:
                    return point
        return None

    return augmented


def _training_gate_title_matches(words, target, category):
    """Ignore only a distance readout such as 4m above the gate title."""
    title = tuple(
        word for word in words
        if not _TRAINING_GATE_DISTANCE_RE.fullmatch(word)
    )
    return title == (target, category)


_TRAINING_WORLD_EXIT_PAGES = frozenset({
    "world", "open_prompt", "gate_walk",
})


def _training_exit_counts_as_world(page):
    """Treat the training entrance (with HUD) as returning to the world.

    After a 资金筹集 result, ``退出历练`` returns to the dungeon gate with the
    world HUD and ``F 开启历练`` still visible.  Upstream's recognizer reports
    that frame as ``open_prompt``/``gate_walk`` rather than ``world``, so its
    default exit check fails even though the result page was left and the
    daily pipeline can continue from the HUD.  Do not accept unknown, menu or
    reward pages here.
    """
    return page in _TRAINING_WORLD_EXIT_PAGES


_TRAINING_REWARD_CONFIRM_REASON = "未确认目标指引或交互提示，停止移动"
_TRAINING_REWARD_CONFIRM_TIMEOUT = 10.0


def _training_reward_wait_timeout(timeout, reason, reward):
    """Give only the post-battle reward approach a longer settle window.

    On 2026-12-30 the second run (started with the result page's 再来一次)
    had just turned 1800 px toward a reward marker when the 3-second
    confirmation window expired; the screenshot taken about a second later
    showed the normal open-world HUD again.  Waiting longer for the same
    accepted reward navigation page cannot click or move anything.  Other
    waits and all non-reward timeouts stay unchanged.
    """
    if (reward and str(reason) == _TRAINING_REWARD_CONFIRM_REASON
            and float(timeout) == 3.0):
        return _TRAINING_REWARD_CONFIRM_TIMEOUT
    return timeout


def _training_reward_turn_side(page):
    """Return left/right for a ``reward_*`` navigation page, else None."""
    text = str(page or "")
    if not text.startswith("reward_"):
        return None
    return text.split("_", 1)[1].split("_", 1)[0]


def _training_keep_rightward_scan(last_action, page):
    """Keep a rightward reward scan going when a left edge crest appears.

    Ported from OK-SPA main's ``TrainingFlow._approach`` guard.  Turning left
    at that point undoes the rightward scan and can bounce between the same
    two frames forever (observed 2026-12-30 22:02-22:04 at -568 px).  Continue
    scanning right until the marker is confirmed on the right or in the
    centre band.
    """
    return (last_action == "scan"
            and _training_reward_turn_side(page) == "left")


_TRAINING_REWARD_WALK_PASSES = 3
_TRAINING_APPROACH_EXHAUSTED = "接近目标未完成，未继续移动"


def _training_approach_reward_with_extra_walk(flow, approach, view, walk, prompt):
    """Allow bounded extra forward steps when the reward marker is still shown.

    Upstream caps reward walking at 18 steps.  On 2026-12-30 the real
    ``training_mark`` icon was still 15 m away after that budget, so the
    approach raised ``接近目标未完成，未继续移动`` while a centered
    ``reward_walk`` view was still confirmed.  Up to
    ``_TRAINING_REWARD_WALK_PASSES`` budgets are allowed, but only after a
    fresh sample still shows ``reward_walk``.  Any other page or error stops
    immediately; no input is sent by this helper itself.
    """
    for attempt in range(_TRAINING_REWARD_WALK_PASSES):
        try:
            return approach(flow, view, walk, prompt, reward=True)
        except RuntimeError as exc:
            if (attempt >= _TRAINING_REWARD_WALK_PASSES - 1
                    or str(exc) != _TRAINING_APPROACH_EXHAUSTED):
                raise
            flow._report_navigation(
                f"领奖点仍可见，继续向前移动（追加第 {attempt + 1} 次步数预算）"
            )
            fresh = flow.sample(True)
            if getattr(fresh, "page", None) != walk:
                raise
            view = fresh


def _install_training_gate_ocr_patch(training_flow):
    """Accept the gate title when its world distance label is also OCR'd.

    Upstream requires the gate ROI's OCR words to be exactly
    (target, category).  After fast travel on 2026-12-28 the player stood
    at 4m, so OCR returned (\"4m\", target, category) for the whole 32s
    entrance wait and the task failed before entering.  Keep upstream's
    HUD anchor and both title lines; ignore only distance readouts.
    """
    if getattr(training_flow, "_sp_gate_distance_ocr_patch", False):
        return

    original = training_flow._recognize_target

    def with_gate_distance_label(frame, task, hit, target):
        view = original(frame, task, hit, target)
        if view.page != "unknown" or target == training_flow.EXERCISE:
            return view
        if not hit("hud_h", 310, 25, 365, 88, .84):
            return view
        try:
            words = tuple(
                word.text for word in
                training_flow._read(task, frame, _TRAINING_GATE_WORDS_ROI)
            )
        except Exception:
            return view
        if _training_gate_title_matches(
                words, target, training_flow._category(target)):
            return training_flow.Scene("gate_walk")
        return view

    training_flow._recognize_target = with_gate_distance_label
    training_flow._sp_gate_distance_ocr_patch = True


def _install_battle_mode_task():
    """Switch the game's combat operation mode through its settings UI."""
    from ok.task.exceptions import TaskDisabledException
    from src.game_focus import focus_game_window
    from src.tasks.MyBaseTask import MyBaseTask

    _MENU_GEAR = (1562, 327)
    _COMBAT_TAB = (1212, 64)
    _SETTINGS_CLOSE = (1846, 62)
    _MODE_FIELD_X = 1600

    class SpBattleModeTask(MyBaseTask):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.name = "切换战斗操作模式"
            self.description = (
                "进入游戏「设置 → 战斗」，核对并切换「操作模式」，再关闭设置回到"
                "大世界。用于战斗脚本进入前启用简化模式、退出后恢复经典模式；"
                "不修改辅助化解、进攻辅助等其它设置。"
            )
            self.default_config.update({"Battle Mode": "经典模式"})
            self.config_description["Battle Mode"] = (
                "目标操作模式：简化模式或经典模式。"
            )

        def _pairs(self):
            if self.exit_is_set():
                raise TaskDisabledException()
            try:
                self.next_frame()
            except TaskDisabledException:
                raise
            except Exception:
                pass
            try:
                boxes = self.ocr(threshold=0.45) or []
            except TaskDisabledException:
                raise
            except Exception:
                boxes = []
            pairs = []
            for box in boxes:
                name = _compact_ocr_name(getattr(box, "name", ""))
                if name:
                    pairs.append((name, box))
            return pairs

        def _open_combat_settings(self):
            deadline = time.monotonic() + 35.0
            while time.monotonic() < deadline:
                pairs = self._pairs()
                kind = _battle_mode_page_kind([name for name, _ in pairs])
                if kind == _BATTLE_MODE_PAGE_COMBAT:
                    return pairs
                if kind == _BATTLE_MODE_PAGE_MENU:
                    self.click(*_MENU_GEAR)
                    self.sleep(1.4)
                    continue
                if kind == _BATTLE_MODE_PAGE_WORLD:
                    self.send_key("esc", after_sleep=1.2)
                    continue
                if kind == _BATTLE_MODE_PAGE_TRAINING:
                    # Training can end on its category/card panel (for
                    # example with no affordable run).  Esc leaves that
                    # panel to the main menu, from which settings are safe.
                    self.send_key("esc", after_sleep=1.2)
                    continue
                if kind == _BATTLE_MODE_PAGE_SETTINGS:
                    # The combat tab is stable at this 16:9 client layout.
                    # Fall back to cycling tabs if a client update moves it.
                    self.click(*_COMBAT_TAB)
                    self.sleep(1.1)
                    pairs = self._pairs()
                    if _battle_mode_page_kind(
                            [name for name, _ in pairs]) == _BATTLE_MODE_PAGE_COMBAT:
                        return pairs
                    for _ in range(14):
                        self.send_key("e", after_sleep=0.9)
                        pairs = self._pairs()
                        if _battle_mode_page_kind(
                                [name for name, _ in pairs]) == _BATTLE_MODE_PAGE_COMBAT:
                            return pairs
                    break
                self.sleep(0.7)
            raise RuntimeError(
                "战斗操作模式：未能打开游戏「设置 → 战斗」中的操作模式页面；"
                "未盲点或修改辅助设置。"
            )

        def _set_mode(self, pairs, mode):
            for attempt in range(3):
                row_y = _battle_mode_row_y(pairs)
                if row_y is None:
                    self.sleep(0.6)
                    pairs = self._pairs()
                    continue
                current = _battle_mode_row_value(pairs, row_y)
                if current == mode:
                    return
                self.click(_MODE_FIELD_X, int(round(row_y)))
                self.sleep(0.55)
                after = self._pairs()
                options = _battle_mode_options_below(after, row_y)
                if set(options) != set(_BATTLE_MODE_OPTIONS):
                    # Only click an option after both labels are visible below
                    # the row; otherwise a missed dropdown could hit another
                    # setting's control.
                    self.send_key("esc", after_sleep=0.5)
                    pairs = self._pairs()
                    continue
                self.click_box(options[mode])
                self.sleep(0.9)
                pairs = self._pairs()
                row_y = _battle_mode_row_y(pairs)
                current = (
                    _battle_mode_row_value(pairs, row_y)
                    if row_y is not None else None
                )
                if current == mode:
                    return
            raise RuntimeError(
                "战斗操作模式：未能确认切换为「" + mode + "」；"
                "请检查游戏设置页后重试。"
            )

        def _return_to_world(self, *, best_effort=False, from_settings=False):
            if from_settings:
                # We just changed the mode from this settings page.  Close it
                # directly instead of waiting for another full-page OCR to
                # classify a frame that is already known to be the settings.
                self.click(*_SETTINGS_CLOSE)
                self.sleep(1.0)
            deadline = time.monotonic() + 25.0
            while time.monotonic() < deadline:
                pairs = self._pairs()
                kind = _battle_mode_page_kind([name for name, _ in pairs])
                if kind == _BATTLE_MODE_PAGE_WORLD:
                    return True
                if kind in (_BATTLE_MODE_PAGE_COMBAT, _BATTLE_MODE_PAGE_SETTINGS):
                    self.click(*_SETTINGS_CLOSE)
                    self.sleep(0.9)
                    continue
                if kind == _BATTLE_MODE_PAGE_MENU:
                    self.send_key("esc", after_sleep=1.0)
                    continue
                if best_effort:
                    self.sleep(0.6)
                    continue
                self.sleep(0.6)
            return False

        def run(self):
            mode = _battle_mode_label(self.config.get("Battle Mode"))
            if mode is None:
                raise RuntimeError(
                    "战斗操作模式：Battle Mode 只能是简化模式或经典模式。"
                )
            try:
                focus_game_window()
            except Exception:
                pass
            self.sleep(0.4)
            try:
                pairs = self._open_combat_settings()
                self._set_mode(pairs, mode)
                if not self._return_to_world(from_settings=True):
                    raise RuntimeError(
                        "战斗操作模式：设置已处理，但未能确认退出设置并回到大世界。"
                    )
            except TaskDisabledException:
                raise
            except Exception:
                try:
                    self._return_to_world(best_effort=True)
                except Exception:
                    pass
                raise
            message = (
                "战斗操作模式已确认：" + mode + "；已退出设置并返回大世界。"
            )
            self.info_set("Task Result", message)
            self.log_info(message, notify=False)
            return True

    SpBattleModeTask.__module__ = "__main__"
    globals()["SpBattleModeTask"] = SpBattleModeTask
    return SpBattleModeTask


def _install_cultivation_stamina_task():
    """Register a task that uses the in-game 培养目标 shortfall screen.

    It opens 待办事项 → 历练 → 培养目标, reads which ordinary training
    dungeons the current target still needs, picks the first visible one and
    then delegates the actual travel/fight/claim to upstream
    AutoTrainingTask.  The chosen dungeon is injected into the config at run
    time, so the daily flow does not need a hard-coded material mapping.
    """
    from ok.task.exceptions import TaskDisabledException
    from src import training_options
    import src.training_flow as training_flow
    from src.tasks.AutoTrainingTask import AutoTrainingTask

    dungeon_to_category = {}
    for category in training_options.SUPPORTED_CATEGORIES:
        for name in training_options.dungeons_in(category):
            dungeon_to_category[str(name)] = str(category)
    if not dungeon_to_category:
        raise RuntimeError("OK-SPA 未提供可用的普通历练副本列表。")

    # 1.0.0.36's training card price no longer matches the upstream
    # training_catalog_price template, while the heading, category tab,
    # selected-category marker, card icon and 前往 button still do.  The
    # original _list_target therefore rejects every correct card.  Keep its
    # strict template checks but supply the missing price anchor from the 前往
    # button in the same card; the real stamina bill is still read and
    # verified later by TrainingRunner before any reward is claimed.
    if not getattr(training_flow, "_sp_target_price_fallback", False):
        _original_list_target = training_flow._list_target

        def _list_target_with_price_fallback(frame, hit, target):
            group = training_flow._category(target)

            def fallback_hit(key, x1, y1, x2, y2, threshold=0.90):
                point = hit(key, x1, y1, x2, y2, threshold)
                if point is not None:
                    return point
                if key == "training_catalog_gear_price":
                    card_x = x1 - 65
                    return hit(
                        "training_gear_go", card_x - 62, 790,
                        card_x + 64, 880, 0.83,
                    )
                if key != "training_catalog_price":
                    return None
                # price ROI is (x-133 .. x-53, button_y-27 .. button_y+27)
                card_x = x1 + 133
                button_y = y1 + 27
                if group == "日常筹备":
                    go_key = "training_go"
                elif group == "行装整顿":
                    go_key = "training_gear_go"
                elif group == "潜质探索" or group == "手法积累":
                    go_key = "training_potential_go"
                else:
                    return None
                go = hit(
                    go_key, card_x - 52, button_y - 29,
                    card_x + 53, button_y + 29, 0.83,
                )
                if go is None:
                    return None
                # Match the expected price-to-go geometry (about 93 px left,
                # same row) so the original strict checks still run.
                return (go[0] - 93, go[1])

            return _original_list_target(frame, fallback_hit, target)

        training_flow._list_target = _list_target_with_price_fallback
        training_flow._sp_target_price_fallback = True

    # The game can show a "模式切换" consent dialog during the first training
    # fight: "是否开启辅助化解？".  The upstream combat loop does not consume
    # that modal and otherwise holds attack until the combat timeout.  Confirm
    # it only when its surrounding text and one unique 确认 button are visible.
    if not getattr(training_flow, "_sp_assist_prompt_patch", False):
        _original_combat_action = training_flow.TrainingFlow._combat_action

        def _combat_action_with_assist_prompt(
            self, frame, hit, view, hold, policy, interaction
        ):
            now = self.clock()
            last_check = getattr(self, "_sp_assist_prompt_checked_at", None)
            if last_check is None or now - last_check >= 1.0:
                self._sp_assist_prompt_checked_at = now
                try:
                    boxes = self.task.ocr(
                        frame=frame, threshold=0.5, log=False, screenshot=False
                    ) or []
                except TypeError:
                    boxes = self.task.ocr(frame=frame, threshold=0.5) or []
                confirm = _assist_prompt_confirm_box(boxes)
                if confirm is not None:
                    self._sp_assist_prompt_active = True
                    self._sp_assist_prompt_seen = now
                    attempts = int(getattr(self, "_sp_assist_prompt_clicks", 0))
                    last_click = float(
                        getattr(self, "_sp_assist_prompt_last_click", -1e9)
                    )
                    if now - last_click < 1.5:
                        return None
                    if attempts >= 2:
                        raise RuntimeError(
                            "检测到「是否开启辅助化解」确认框，点击两次后仍在；"
                            "已停止战斗，请手动核对。"
                        )
                    hold.release()
                    self.guard()
                    point = (
                        float(getattr(confirm, "x", 0) or 0)
                        + float(getattr(confirm, "width", 0) or 0) / 2,
                        float(getattr(confirm, "y", 0) or 0)
                        + float(getattr(confirm, "height", 0) or 0) / 2,
                    )
                    self._click(point)
                    self._sp_assist_prompt_clicks = attempts + 1
                    self._sp_assist_prompt_last_click = now
                    try:
                        self.task.log_info(
                            "历练战斗：检测到「是否开启辅助化解」确认框，"
                            f"已点击「确认」（第 {attempts + 1} 次）。"
                        )
                    except Exception:
                        pass
                    self._sleep(0.4)
                    return None
                self._sp_assist_prompt_active = False
                if now - float(getattr(self, "_sp_assist_prompt_seen", -1e9)) >= 3.0:
                    # Closed for at least three seconds: a later fight starts a
                    # fresh two-click allowance.  A single missed OCR frame does
                    # not reset the current dialog's cap.
                    self._sp_assist_prompt_clicks = 0
                    self._sp_assist_prompt_last_click = -1e9
            elif getattr(self, "_sp_assist_prompt_active", False):
                # The dialog was visible at the last OCR check and the next
                # check is not due yet: do not send combat inputs into it.
                return None
            return _original_combat_action(
                self, frame, hit, view, hold, policy, interaction
            )

        training_flow.TrainingFlow._combat_action = _combat_action_with_assist_prompt
        training_flow._sp_assist_prompt_patch = True

    # The gate prompt "F 开启历练" can be readable just before the game
    # accepts the interaction key (right after fast travel).  Upstream waits
    # only 5 seconds after a single F and then stops with
    # "未确认最高已解锁难度或标价".  Retry only while fresh frames still
    # show that same open_prompt; never blind-press on any other page.
    if not getattr(training_flow, "_sp_open_prompt_retry_patch", False):
        _original_training_send = training_flow.TrainingFlow.send

        def _send_with_open_prompt_retry(self, view, *, reward=False):
            result = _original_training_send(self, view, reward=reward)
            if reward or getattr(view, "page", None) != "open_prompt":
                return result
            for attempt in range(2):
                deadline = self.clock() + 2.0
                while self.clock() < deadline:
                    self._sleep(0.10)
                    fresh = self.sample(False)
                    if getattr(fresh, "page", None) != "open_prompt":
                        return result
                try:
                    self.task.log_info(
                        "历练入口：仍看到 F 开启历练，补按一次 F"
                        f"（第 {attempt + 2} 次）。"
                    )
                except Exception:
                    pass
                self._press("f")
                self._sleep(0.06)
            return result

        training_flow.TrainingFlow.send = _send_with_open_prompt_retry
        training_flow._sp_open_prompt_retry_patch = True

    # 2026-12-30 22:02-22:04: after the second run's reward fight, the marker
    # sat near the left ROI edge at -568 px.  A left 200 turn lost it -> scan
    # -> the old 12-28 "reverse by the next finer step" patch turned right
    # 200 -> the same -568 px frame -> repeated every second until the 180-turn
    # limit.  OK-SPA main fixed this shape by continuing the rightward scan
    # whenever a left-side crest appears during an in-progress right scan
    # (``state.last_action == "scan"``), instead of turning left.  Port that
    # guard here and drop the reverse patch that created the 200 px ping-pong.
    if not getattr(training_flow, "_sp_reward_right_sweep_patch", False):
        _original_approach_turn = training_flow.TrainingFlow._approach_turn

        def _approach_turn_with_right_sweep_guard(self, view, state):
            if _training_keep_rightward_scan(
                    getattr(state, "last_action", None),
                    getattr(view, "page", None)):
                state.walk_streak = 0
                state.last_side = None
                state.turn_level = 0
                if state.scan_turns >= training_flow._REWARD_SEARCH_TURNS:
                    raise RuntimeError(
                        f"已转动视角寻找 {state.scan_turns} 步，"
                        "未找到领奖标记或交互提示，停止操作"
                    )
                if state.turns_made >= training_flow._REWARD_TURN_LIMIT:
                    raise RuntimeError(
                        f"历练领奖视角调整超过 {training_flow._REWARD_TURN_LIMIT} 步"
                        "仍未确认交互提示，停止操作"
                    )
                state.scan_turns += 1
                state.turns_made += 1
                self._turn("right")
                state.last_action = "scan"
                self._report_navigation(
                    "扫描中看到左侧边缘标记，继续向右转动视角寻找"
                    f"（第 {state.scan_turns}/"
                    f"{training_flow._REWARD_SEARCH_TURNS} 步，"
                    f"本步转动 {abs(training_flow._TURN_STEPS['right'])} 像素）"
                )
                return
            return _original_approach_turn(self, view, state)

        training_flow.TrainingFlow._approach_turn = (
            _approach_turn_with_right_sweep_guard
        )
        training_flow._sp_reward_right_sweep_patch = True

    # 2026-12-30 22:10: after the battle the real reward marker was ~25 m
    # away; the 18-step budget (W held only 0.12/0.22/0.36 s per step) left
    # it 15 m away and upstream raised "接近目标未完成".  Grant bounded extra
    # walking budgets only while a fresh frame still confirms reward_walk;
    # 3 passes cap it at 54 steps and any other page/error still stops.
    if not getattr(training_flow, "_sp_reward_walk_budget_patch", False):
        _original_training_approach = training_flow.TrainingFlow._approach

        def _approach_with_reward_walk_budget(
                self, view, walk, prompt, *, reward=False):
            if not reward:
                return _original_training_approach(
                    self, view, walk, prompt, reward=False,
                )
            return _training_approach_reward_with_extra_walk(
                self, _original_training_approach, view, walk, prompt,
            )

        training_flow.TrainingFlow._approach = (
            _approach_with_reward_walk_budget
        )
        training_flow._sp_reward_walk_budget_patch = True

    # 2026-12-30 21:50: after the second run (launched from the result page's
    # retry button) the reward approach turned 1800 px toward a marker and then
    # failed ``未确认目标指引或交互提示，停止移动`` after its 3-second window.
    # The post-failure screenshot about a second later showed the world HUD
    # (H/Alt) again.  Extend only this reward-mode confirmation window so a
    # transient HUD/marker recognition gap can settle; still bounded at 10 s,
    # sends no input, and leaves every other wait and page guard unchanged.
    if not getattr(training_flow, "_sp_reward_confirm_settle_patch", False):
        _original_training_wait = training_flow.TrainingFlow.wait

        def _wait_with_reward_settle_window(
                self, accepted, timeout=10, *,
                reason="未确认历练下一步，停止操作", reward=False,
                expected=None):
            timeout = _training_reward_wait_timeout(timeout, reason, reward)
            return _original_training_wait(
                self, accepted, timeout, reason=reason, reward=reward,
                expected=expected,
            )

        training_flow.TrainingFlow.wait = _wait_with_reward_settle_window
        training_flow._sp_reward_confirm_settle_patch = True

    # 2026-12-28 21:59: the 纯化实验（潜质探索） 2x claim succeeded, and the
    # result screen showed 历练成功 + three 双倍 badges at y≈523.  Upstream
    # only searched the old y=410..492 badge slot, so double_badge stayed
    # False; wait(expected="double") waited 14 seconds and reported the
    # claim as unconfirmed ("Training settlement was not confirmed after
    # the claim click").  Extend only the template-hit lookup for
    # training_double; the same helper downgrades ambiguous world reward
    # markers to not-visible so the bounded scan can continue.  Do not
    # retry claim clicks or weaken page checks.
    if not getattr(training_flow, "_sp_result_double_badge_v2_patch", False):
        _original_training_make_hit = training_flow.make_hit

        def _make_hit_with_new_double_badge(frame):
            return _augment_training_hit(_original_training_make_hit(frame))

        training_flow.make_hit = _make_hit_with_new_double_badge
        training_flow._sp_result_double_badge_v2_patch = True

    # 2027-01-02: leaving the 资金筹集 result page returns to the dungeon gate
    # with the world HUD and "F 开启历练" visible.  Upstream's post-exit
    # reader reports that frame as open_prompt (or gate_walk), then its
    # TrainingRunner refuses to count it as returned_home because it only
    # accepts world.  The receipt was already verified; normalize only these
    # verified exit views so the daily pipeline can continue from the HUD.
    if not getattr(training_flow, "_sp_exit_entrance_patch", False):
        _original_training_exit_result = training_flow.TrainingFlow.exit_result

        def _exit_result_accepting_training_entrance(self, result):
            end_view = _original_training_exit_result(self, result)
            page = str(getattr(end_view, "page", "") or "")
            if page == "world" or not _training_exit_counts_as_world(page):
                return end_view
            try:
                self.task.log_info(
                    "培养目标：退出结算后停在历练入口，已确认大世界 HUD（"
                    + page + "），接受为返回世界。",
                    notify=False,
                )
            except Exception:
                pass
            return replace(end_view, page="world")

        training_flow.TrainingFlow.exit_result = (
            _exit_result_accepting_training_entrance
        )
        training_flow._sp_exit_entrance_patch = True

    _install_training_gate_ocr_patch(training_flow)

    class SpCultivationStaminaTask(AutoTrainingTask):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.name = "按培养目标清体力"
            self.description = (
                "从待办事项 → 历练 → 培养目标读取「培养还需获取资源」，"
                "选择第一个可见的普通历练副本；若没有普通来源则改为刷钱"
                "（「资金筹集」，日常筹备），再交给 AutoTrainingTask "
                "执行最高难度、战斗和核对领奖。只消费当前体力，不买体力；"
                "不会进入采集区、大世界敌人或重案回顾。"
            )
            self.default_config["Dry Run"] = False
            self.config_description["Dry Run"] = (
                "仅打开培养目标并记录会选择的副本，不进入副本、不消耗体力。"
            )

        def _sp_ocr_boxes(self, labels=None, *, threshold=0.45, region=None):
            if self.exit_is_set():
                raise TaskDisabledException()
            # OCR uses the executor's last frame; explicitly refresh it so a
            # long wait never reads a stale screen.
            try:
                self.next_frame()
            except TaskDisabledException:
                raise
            except Exception:
                pass
            kwargs = {}
            if region is not None:
                kwargs = {
                    "x": region[0], "y": region[1],
                    "to_x": region[2], "to_y": region[3],
                }
            try:
                if labels:
                    kwargs["match"] = list(labels)
                return self.ocr(threshold=threshold, **kwargs) or []
            except TaskDisabledException:
                raise
            except Exception:
                return []

        def _wait_for(self, labels, timeout=0.0, threshold=0.45):
            deadline = time.monotonic() + timeout
            while True:
                boxes = self._sp_ocr_boxes(labels, threshold=threshold)
                if boxes:
                    return boxes[0]
                if time.monotonic() >= deadline:
                    # One compact diagnostic is much cheaper than guessing why
                    # a page was not recognised after a client update.
                    try:
                        all_boxes = self.ocr(threshold=0.5) or []
                        names = [
                            str(getattr(box, "name", "")) for box in all_boxes
                        ]
                        self.log_info(
                            "培养目标 OCR 超时（" + "/".join(labels) + "）："
                            + (" | ".join(names[:80]) or "无文字"),
                            notify=False,
                        )
                    except Exception:
                        pass
                    return None
                self.sleep(0.6)

        def _select_training_tab(self):
            # The breadcrumb at the top-left also says 历练 (around x=134).
            # Wait for the real top-strip tab (clearly to the right) so a tab
            # remembered as 城中漫游 by the daily task is switched correctly.
            deadline = time.monotonic() + 10.0
            seen = []
            while True:
                # Some frames merge adjacent labels or keep a space in the
                # strip; compare after removing whitespace over the full OCR
                # result instead of relying on OK's exact-name match filter.
                for box in self._sp_ocr_boxes(threshold=0.45):
                    name = "".join(str(getattr(box, "name", "") or "").split())
                    if "历练" not in name:
                        continue
                    seen.append(
                        "(" + str(getattr(box, "x", "?")) + ","
                        + str(getattr(box, "y", "?")) + ",w="
                        + str(getattr(box, "width", "?")) + ")"
                    )
                    center_x = (
                        float(getattr(box, "x", 0) or 0)
                        + float(getattr(box, "width", 0) or 0) / 2
                    )
                    if center_x > 300.0:
                        self.click_box(box, after_sleep=1.0)
                        return
                if time.monotonic() >= deadline:
                    raise RuntimeError(
                        "培养目标导航：顶部未识别到「历练」页签；"
                        + ("box=" + ";".join(seen[-12:]) if seen else "OCR 未返回历练")
                    )
                self.sleep(0.5)

        def _open_target_page(self):
            # Usually the daily task has just returned to the world HUD.  Esc
            # opens the main menu; if we were already on a menu or on the
            # target page, retry once so a stale page cannot be mistaken for
            # the main menu.
            menu_ready = False
            for _ in range(4):
                self.send_key("esc", after_sleep=1.0)
                if self._wait_for(["城中大事"], timeout=2.0, threshold=0.5) is not None:
                    menu_ready = True
                    break
            if not menu_ready:
                suffix = ""
                try:
                    snapshot = self.ocr(threshold=0.5) or []
                    suffix = "；OCR=" + " | ".join(
                        str(getattr(box, "name", "")) for box in snapshot[:60]
                    )
                except Exception as exc:
                    suffix = "；OCR错误=" + type(exc).__name__ + ": " + str(exc)
                raise RuntimeError(
                    "培养目标导航：Esc 后未识别到主菜单「城中大事」。" + suffix
                )

            entry = self._wait_for(["待办事项"], timeout=2.0, threshold=0.4)
            if entry is None:
                raise RuntimeError("培养目标导航：主菜单未找到「待办事项」。")
            self.click_box(entry, after_sleep=1.2)
            # "历练" also appears in the top-left breadcrumb, so wait for a
            # tab-only label before reading the full tab strip.
            if self._wait_for(["希尔伯特旅馆", "假想实验", "作战范式"], timeout=10.0, threshold=0.45) is None:
                raise RuntimeError("培养目标导航：点击待办事项后未看到历练页签。")

            # The panel remembers the last top tab and left card.  Select them
            # explicitly so the task also works after the player used another
            # tab or a fresh client.
            self._select_training_tab()
            card = self._wait_for(["培养目标"], timeout=10.0, threshold=0.45)
            if card is None:
                raise RuntimeError("培养目标导航：历练左栏未找到「培养目标」。")
            self.click_box(card, after_sleep=1.2)
            if self._wait_for(["培养还需获取资源"], timeout=12.0, threshold=0.45) is None:
                raise RuntimeError("培养目标导航：未看到「培养还需获取资源」页面。")
            self.sleep(0.8)

        def _read_choice(self):
            labels = list(dungeon_to_category)
            return _search_cultivation_choice(
                lambda: self._sp_ocr_boxes(labels, threshold=0.45),
                self.scroll,
                self.sleep,
                lambda boxes: _select_cultivation_dungeon(
                    boxes, dungeon_to_category
                ),
            )

        def run(self):
            self._open_target_page()
            chosen = _cultivation_choice_or_money(
                self._read_choice(), dungeon_to_category
            )
            if chosen is None:
                raise RuntimeError(
                    "培养目标：已检查当前页及上下滚动位置，未发现普通历练来源，"
                    "且当前训练选项中没有「资金筹集」，无法按设置改为刷钱；"
                    "未进入副本、未消耗体力。"
                )
            dungeon, category, money_fallback = chosen
            if money_fallback:
                self.log_info(
                    "培养目标：已检查当前页及上下滚动位置，未发现普通历练来源，"
                    "改为刷钱：选择「" + dungeon + "」（" + category + "）。",
                    notify=False,
                )
            else:
                self.log_info(
                    "培养目标缺料：选择「" + dungeon + "」（" + category + "）。",
                    notify=False,
                )
            # AutoTrainingTask starts from the ordinary training catalogue.
            # Leave the 培养目标 sub-page on the chosen category so F2 reopens
            # a screen its existing list navigation recognises.
            category_box = self._wait_for([category], timeout=3.0, threshold=0.45)
            if category_box is None:
                raise RuntimeError(
                    "培养目标导航：选中副本后未找到分类入口「" + category + "」。"
                )
            self.click_box(category_box, after_sleep=1.2)
            self.sleep(0.8)
            if bool(self.config.get("Dry Run", False)):
                prefix = "培养目标试运行"
                if money_fallback:
                    prefix += "（无普通来源，改为刷钱）"
                message = (
                    prefix + "：选择「" + dungeon + "」（" + category
                    + "），未进入副本、未消耗体力。"
                )
                self.info_set("Task Result", message)
                self.log_info(message, notify=False)
                return True

            # AutoTrainingTask reads these values in _run_training().  Feed it
            # the choice just read from the game, then use its verified
            # highest-difficulty, combat and receipt flow unchanged.  We stay
            # on the ordinary category card list: its goto_list() explicitly
            # accepts that page, whereas ESC from this sub-view did not leave
            # 待办事项 in our 1.0.0.36 test.
            self.config["Training Dungeon Category"] = category
            self.config[category] = dungeon
            result = super().run()
            if not result:
                # Keep the exact failing screen for versioned UI repairs.  This
                # is local diagnostics only (no screenshot is committed).
                try:
                    import cv2
                    frame = self.next_frame()
                    if frame is not None:
                        target = Path(os.environ.get("TEMP", ".")) / "mga_sp_training_failure.png"
                        cv2.imwrite(str(target), frame)
                except Exception:
                    pass
            previous = str(self.info_get("Task Result") or "")
            prefix = "培养目标清体力"
            if money_fallback:
                prefix += "（无普通来源，改为刷钱）"
            self.info_set(
                "Task Result",
                prefix + "：" + dungeon + "（" + category + "）\n" + previous,
            )
            return result

    SpCultivationStaminaTask.__module__ = "__main__"
    globals()["SpCultivationStaminaTask"] = SpCultivationStaminaTask
    return SpCultivationStaminaTask


def _maybe_record_vision_failure(
    task, task_key, result_path, detail, *, stop_path=None,
):
    """Attach read-only local VLM observations to a failed step.

    Runs only after the task itself failed and while the game is still open.
    The result is diagnostic only: it never supplies input, a claim decision
    or a receipt.  Every failure here is swallowed so the original task
    outcome and detail remain intact.
    """
    if str(task_key) == "SpBattleModeTask":
        # This helper is a short settings-only step used before/after combat.
        # Its plain OCR error is actionable; a 180 s local-VLM diagnosis only
        # delays the cleanup and can push the hidden step past its timeout.
        return detail
    try:
        if stop_path is not None and stop_path.is_file():
            return detail
        import sp_vision_fallback

        config = sp_vision_fallback.vision_config()
        if not config.get("enabled"):
            return detail
        frame = task.next_frame()
        if frame is None:
            return detail
        import cv2

        image_path = result_path.with_suffix(".vision.png")
        if not cv2.imwrite(str(image_path), frame):
            return detail
        out_path = result_path.with_suffix(".vision.json")
        height, width = (frame.shape[0], frame.shape[1]) if (
            getattr(frame, "shape", None) is not None and len(frame.shape) >= 2
        ) else (1080, 1920)
        context = {
            "task": str(task_key),
            "detail": str(detail or "")[:1600],
            "image_name": image_path.name,
            "width": int(width),
            "height": int(height),
        }
        analysis = sp_vision_fallback.run_vision_inference(
            image_path, context, out_path, config
        )
        line = sp_vision_fallback.analysis_detail_line(analysis, out_path.name)
        if not line:
            return detail
        return (str(detail or "").rstrip() + "\n" + line).strip()
    except Exception as exc:
        try:
            print(
                "vision fallback skipped:",
                type(exc).__name__, str(exc)[:200],
                file=sys.stderr, flush=True,
            )
        except Exception:
            pass
        return detail


def main() -> int:
    scripts_dir = Path(__file__).resolve().parent
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))

    task_key, result_path, stop_path, override_path = _parse_args()
    working_dir = Path.cwd().resolve()
    if str(working_dir) not in sys.path:
        sys.path.insert(0, str(working_dir))

    from nte_session import require_run_session

    require_run_session()

    # Python 3.12 + six 1.17: some import-inspection paths (e.g. Qt/shiboken
    # import hooks) walk sys.meta_path and ask six's importer for its _path.
    # The importer never defined one, which makes otherwise unrelated task code
    # fail with "'_SixMetaPathImporter' object has no attribute '_path'".
    # Supplying the no-op attribute is the standard compatibility shim.
    try:
        import six

        if not hasattr(six._SixMetaPathImporter, "_path"):
            six._SixMetaPathImporter._path = ""
    except Exception:
        pass

    if task_key == "sp.start":
        target_key = "SpStartTask"
    elif task_key == "sp.battle_mode":
        target_key = "SpBattleModeTask"
    elif task_key == "sp.target_training":
        target_key = "SpCultivationStaminaTask"
    else:
        target_key = task_key
    overrides = _load_overrides(override_path)
    status: dict[str, str] = {}

    try:
        os.environ["OK_DISABLE_PYAPPIFY"] = "1"
        sys.argv = [str(working_dir / "main.py"), "--headless"]

        from ok import OK, TaskDisabledException
        from src.config import config

        if target_key == "SpStartTask":
            _install_start_task()
        elif target_key == "SpBattleModeTask":
            _install_battle_mode_task()
        elif target_key == "SpCultivationStaminaTask":
            _install_cultivation_stamina_task()
        elif target_key == "AutoCardGameTask":
            _install_cardgame_policy()
        elif target_key == "AutoCoffeeIdleTask":
            from src.coffee import adapter

            adapter.read_reward = _idle_reward_reader(adapter.read_reward)
        elif target_key in ("AutoDailyTask", "AutoEstateTask"):
            _install_estate_policy()

        settings = dict(config)
        settings.pop("gui", None)
        settings.update(
            use_gui=False,
            custom_tasks=False,
            plugin=False,
            trigger_tasks=[],
        )
        settings["screenshots_folder"] = str(result_path.with_suffix(".screenshots"))
        settings["mcp"] = {**(settings.get("mcp") or {}), "enabled": False}
        onetime_tasks = list(config.get("onetime_tasks", []))
        if target_key == "SpStartTask":
            onetime_tasks.append(["__main__", "SpStartTask"])
        elif target_key == "SpBattleModeTask":
            onetime_tasks.append(["__main__", "SpBattleModeTask"])
        elif target_key == "SpCultivationStaminaTask":
            onetime_tasks.append(["__main__", "SpCultivationStaminaTask"])
        settings["onetime_tasks"] = onetime_tasks

        runtime = OK(settings)
        done = Event()

        def watch():
            while not done.wait(0.25):
                if stop_path.is_file():
                    runtime.exit_event.set()
                    return

        task = None
        tracker = Thread(target=watch, daemon=True)
        tracker.start()
        try:
            task, _ = runtime.get_task(target_key)
            from flow_pause_hooks import install_ok_pause

            install_ok_pause(task.executor, stop_path)
            task.config = dict(task.config or task.default_config or {})
            if overrides:
                task.config.update(overrides)
            if (target_key == "AutoCardGameTask"
                    and task.config.get("Claim Rewards") is True
                    and task.config.get("Reward Claim Limit") == 0):
                print("红藤卡牌：已开启领奖，但 Reward Claim Limit 为 0，本次只推关，不领奖。", flush=True)
            task.config["Exit After Task"] = False

            original_run = task.run

            def record_run():
                try:
                    returned = original_run()
                    error = task.info_get("Error")
                    info = task.info_get("Task Result") or task.info_get("结果") or ""
                    if returned is False or error:
                        detail = str(error or info or "OK-SPA 报告任务失败。")
                        detail = _maybe_record_vision_failure(
                            task, target_key, result_path, detail,
                            stop_path=stop_path,
                        )
                        status.update(status="failed", detail=detail)
                    else:
                        status.update(
                            status="completed",
                            detail=str(info or "OK-SPA 任务正常结束，处理明细见日志。"),
                        )
                    return returned
                except TaskDisabledException:
                    stopped = stop_path.is_file()
                    status.update(
                        status="cancelled" if stopped else "failed",
                        detail="已停止任务。" if stopped else "OK-SPA 中止了任务。",
                    )
                    raise
                except Exception as exc:
                    detail = str(exc) or type(exc).__name__
                    detail = _maybe_record_vision_failure(
                        task, target_key, result_path, detail,
                        stop_path=stop_path,
                    )
                    status.update(status="failed", detail=detail)
                    raise

            task.run = record_run
            runtime.run_task(task, exit_after=False)
        except TaskDisabledException:
            stopped = stop_path.is_file()
            status.update(
                status="cancelled" if stopped else "failed",
                detail="已停止任务。" if stopped else "OK-SPA 中止了任务。",
            )
        except Exception as exc:
            traceback.print_exc()
            if not status:
                status.update(status="failed", detail=str(exc) or type(exc).__name__)
        finally:
            done.set()
            try:
                runtime.quit()
            except Exception:
                traceback.print_exc()
    except Exception as exc:
        traceback.print_exc()
        if not status:
            status.update(status="failed", detail=str(exc) or type(exc).__name__)

    if not status:
        status.update(status="failed", detail="OK-SPA 未进入任务执行阶段。")
    result_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = result_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(status, ensure_ascii=False), encoding="utf-8")
    temporary.replace(result_path)
    # OK-SPA's OpenVINO/ONNX runtime can leave non-daemon helper threads
    # behind after runtime.quit().  The task is already finished and its
    # result is on disk, so skip Python's interpreter shutdown instead of
    # letting the flow runner wait until its timeout and report a false
    # failure.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
