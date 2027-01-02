"""Bridge to the standalone Els00Qan/ok-sp Hilbert Hotel task.

This is a deliberately separate engine: our normal OK-SPA v0.15.8 checkout
has no hotel module, while Els00Qan's portable package ships its own Python
runtime and hotel route implementation.  The bridge writes only hotel-related
settings to that package, runs its documented ``--headless -t hotel`` entry,
and streams its output into the platform step log.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

from app.core.paths import (
    AGENT_PORT,
    ELS_OK_SP_APP_JSON,
    ELS_OK_SP_PYTHON,
    ELS_OK_SP_WORKING_DIR,
)


_TIERS = ("辉煌岁月层级", "窃语与秘辛层级", "摩登时代层级")
_TEAMS = ("首个可用推荐", "推荐队伍 1", "推荐队伍 2", "推荐队伍 3", "手动编队")
_DIFFICULTIES = (0, 1, 2, 3, 4, 5)
HOTEL_SETTINGS_FILE = "settings-standard.json"
_ELS_QUEUE_FILE = ELS_OK_SP_WORKING_DIR / "runtime" / "automation" / "queue.json"
_ELS_WORKER_FILE = ELS_OK_SP_WORKING_DIR / "src" / "worker.py"
_ELS_ROUTE_FILE = ELS_OK_SP_WORKING_DIR / "src" / "hotel_route.py"
_ELS_HOTEL_FILE = ELS_OK_SP_WORKING_DIR / "src" / "hotel.py"
_HOTEL_TTL_ORIGINAL = "HOTEL_ACTION_TTL=.4"
_HOTEL_TTL_PREVIOUS = "HOTEL_ACTION_TTL=15.0  # MGA-HOTEL-ADAPTATION: host OCR latency"
_HOTEL_TTL_ADAPTED = "HOTEL_ACTION_TTL=5.0  # MGA-HOTEL-ADAPTATION: host OCR latency"
_NAV_RECHECK_ORIGINAL = "NAV_RECHECK_MAX=2.0"
_NAV_RECHECK_PREVIOUS = "NAV_RECHECK_MAX=5.0  # MGA-HOTEL-ADAPTATION: host OCR latency"
_NAV_RECHECK_ADAPTED = "NAV_RECHECK_MAX=15.0  # MGA-HOTEL-ADAPTATION: host OCR latency"
_RECOVERY_BUDGETS_ORIGINAL = (
    "SEARCH_TIMEOUT=10.\nCROSSING_TIMEOUT=20.\nCROSSING_LIMIT=30.\n"
    "FINAL_STEP_GRACE=4.\nPROGRESS_WINDOW=5."
)
_RECOVERY_BUDGETS_ADAPTED = (
    "SEARCH_TIMEOUT=120.\nCROSSING_TIMEOUT=420.\nCROSSING_LIMIT=600.\n"
    "FINAL_STEP_GRACE=60.\nPROGRESS_WINDOW=60."
    "  # MGA-HOTEL-ADAPTATION: host OCR latency"
)
_RECOVERY_BUDGETS_PREVIOUS = (
    "SEARCH_TIMEOUT=90.\nCROSSING_TIMEOUT=120.\nCROSSING_LIMIT=150.\n"
    "FINAL_STEP_GRACE=60.\nPROGRESS_WINDOW=60."
    "  # MGA-HOTEL-ADAPTATION: host OCR latency"
)
_TURN_SETTLE_ORIGINAL = "self.until=now+(.06 if name=='search' else .10)"
_TURN_SETTLE_ADAPTED = "self.until=now+1.25  # MGA-HOTEL-ADAPTATION: slow camera settle"
_UNCOVER_LIMIT_ORIGINAL = "UNCOVER_LIMIT=3"
_UNCOVER_LIMIT_ADAPTED = "UNCOVER_LIMIT=8  # MGA-HOTEL-ADAPTATION: low-sensitivity camera"
_CROSS_WINDOW_ORIGINAL = "if point[1]<168:self.cross_until=now+1.35"
_CROSS_WINDOW_ADAPTED = "if point[1]<168:self.cross_until=now+10.0  # MGA-HOTEL-ADAPTATION: slow camera settle"
_LOBBY_DOOR_OCR_ORIGINAL = (
    "    if v is None or stage not in ('','lobby','approach'):return stage\n"
    "    if not stage:\n"
)
_LOBBY_DOOR_OCR_ADAPTED = (
    "    if v is None or stage not in ('','lobby','approach'):return stage\n"
    "    if not stage or stage=='lobby':  # MGA-HOTEL-ADAPTATION: verify door OCR despite template score\n"
)
_HOTEL_FRAME_GATE_ORIGINAL = (
    "if not stable or (not nav and CLOCK()-stamp>(NAV_RECHECK_MAX if sprint_action else .85)):"
)
_HOTEL_FRAME_GATE_ADAPTED = (
    "if not stable or (not nav and CLOCK()-stamp>(HOTEL_ACTION_TTL if hotel_on and not bg and not sprint_action "
    "else (NAV_RECHECK_MAX if sprint_action else .85))):"
    "  # MGA-HOTEL-ADAPTATION: foreground frame gate"
)
_HOTEL_CARD_GATE_ORIGINAL = "if CLOCK()-stamp>=.85 or not refresh_card():"
_HOTEL_CARD_GATE_ADAPTED = (
    "if CLOCK()-stamp>=(HOTEL_ACTION_TTL if hotel_on and not bg else .85) or not refresh_card():"
    "  # MGA-HOTEL-ADAPTATION: foreground card gate"
)
_HOTEL_RECOVERY_LIMIT_ORIGINAL = (
    "limit=(battle_limit if battle else NAV_RECHECK_MAX if sprint_action else\n"
    "                               .8 if recovering else HOTEL_ACTION_TTL)"
)
_HOTEL_RECOVERY_LIMIT_ADAPTED = (
    "limit=battle_limit if battle else HOTEL_ACTION_TTL  # MGA-HOTEL-ADAPTATION: foreground recovery gate"
)

# These are the standalone package's own setting names.  Only the fields
# needed for the headless hotel task are exposed as platform controls.
HOTEL_DEFAULTS: dict[str, Any] = {
    # Upstream default. The worker computes `bg` dynamically from whether
    # the game window is foreground, so this also supports a focused game.
    "background": True,
    "hotel_level": "辉煌岁月层级",
    "hotel_difficulty": 0,
    "hotel_team": 0,
    "hotel_mode": "full",
    "auto_combat": True,
    "hotel_start": True,
    "hotel_route": True,
    "hotel_return": True,
    "hotel_grapple": False,
    "hotel_claim": False,
    "hotel_budget": 60,
    "hotel_double": False,
    "hotel_click_ms": 100,
}

HOTEL_LABELS = {
    "background": "后台运行",
    "hotel_level": "旅馆层级",
    "hotel_difficulty": "旅馆难度",
    "hotel_team": "空队角色选择",
    "hotel_mode": "旅馆运行模式",
    "auto_combat": "自动战斗",
    "hotel_start": "自动跑向沙漏并开战",
    "hotel_route": "自动选卡和过门（测试）",
    "hotel_return": "通关后返回大世界",
    "hotel_grapple": "过门时使用钩索（测试）",
    "hotel_claim": "领取住宿激励（消耗体力）",
    "hotel_budget": "住宿激励预算（点）",
    "hotel_double": "优先双倍领取",
    "hotel_click_ms": "入住/续订点击延迟（毫秒）",
}

HOTEL_DESCRIPTIONS = {
    "background": "默认开启（上游默认）。游戏在前台时走前台输入，切到后台时允许窗口采集和输入；关闭后切出游戏会暂停。",
    "hotel_level": "可选择已解锁的层级；默认辉煌岁月层级。未解锁或无法确认时不会入住。",
    "hotel_difficulty": "0 为沿用游戏当前难度；也可固定 I–V。",
    "hotel_team": "只在队伍四个位置全空时生效；已有队伍保留当前编队。指定队伍不可用时停止。",
    "hotel_mode": "固定为 full（完整通关）：保留原有续订、过门和退房流程，不启用周常/速刷提前结算。",
    "auto_combat": "无人值守必需。旅馆固定使用游戏简化模式战斗；平台在该节点结束后会把游戏操作模式切回经典模式。",
    "hotel_start": "无人值守必需。靠近沙漏并确认 F 开启战斗。",
    "hotel_route": "无人值守必需。按阵容/增益选卡并自动过门，跳过随机事件和无限战斗。",
    "hotel_return": "无人值守必需。完成结算后退房并返回大世界。",
    "hotel_grapple": "可选。过门时识别 F 钩索提示后尝试，默认关闭。",
    "hotel_claim": "可选。开启后会领取途中/通关宝箱，按住宿激励预算消耗体力；默认关闭。",
    "hotel_budget": "仅开启领取住宿激励时生效；值为 60 的倍数，60–240。预算不足不会补体力。",
    "hotel_double": "仅在预算和体力足够 120 时优先领双倍，否则领单倍。",
    "hotel_click_ms": "入住和续订的点击延迟；40–400 毫秒，默认 100。",
}

HOTEL_CONFIG_TYPES: dict[str, Any] = {
    "hotel_level": {
        "type": "drop_down",
        "options": ["", *_TIERS],
        "option_labels": {"": "沿用当前关卡", **{tier: tier for tier in _TIERS}},
    },
    "hotel_difficulty": {
        "type": "drop_down",
        "options": list(_DIFFICULTIES),
        "option_labels": {str(v): ("沿用当前难度" if v == 0 else f"难度 {['', 'I', 'II', 'III', 'IV', 'V'][v]}") for v in _DIFFICULTIES},
    },
    "hotel_team": {
        "type": "drop_down",
        "options": list(range(len(_TEAMS))),
        "option_labels": {str(v): label for v, label in enumerate(_TEAMS)},
    },
    "hotel_mode": {
        "type": "drop_down",
        "options": ["full"],
        "option_labels": {"full": "完整通关（保留续订与原进度）"},
    },
    "hotel_budget": {"min": 0, "max": 240},
    "hotel_click_ms": {"min": 40, "max": 400},
}


class HotelBridgeError(RuntimeError):
    """The hotel engine could not be started or returned an invalid state."""


def installed_hotel_version() -> str:
    try:
        data = json.loads(ELS_OK_SP_APP_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "not-installed"
    version = data.get("current_version")
    return str(version) if version else "unknown"


def _coerce(key: str, value: Any) -> Any:
    default = HOTEL_DEFAULTS[key]
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.lower() in ("true", "false"):
            return value.lower() == "true"
        if isinstance(value, int) and value in (0, 1):
            return bool(value)
        raise ValueError(f"{key} 需要布尔值")
    if isinstance(default, int):
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key} 需要整数") from exc
    return str(value)


def effective_settings(
    existing: dict[str, Any] | None,
    overrides: dict[str, Any] | None,
) -> dict[str, Any]:
    """Merge standalone defaults, an existing file, and this platform step."""
    existing = existing if isinstance(existing, dict) else {}
    overrides = overrides if isinstance(overrides, dict) else {}
    merged = dict(HOTEL_DEFAULTS)
    for key in HOTEL_DEFAULTS:
        if key in existing:
            try:
                merged[key] = _coerce(key, existing[key])
            except ValueError:
                pass
        if key in overrides:
            merged[key] = _coerce(key, overrides[key])
    if merged["hotel_level"] not in ("", *_TIERS):
        raise ValueError("hotel_level 不是可用层级")
    if merged["hotel_difficulty"] not in _DIFFICULTIES:
        raise ValueError("hotel_difficulty 必须为 0–5")
    if merged["hotel_team"] not in range(len(_TEAMS)):
        raise ValueError("hotel_team 必须为 0–4")
    if merged["hotel_budget"] not in (0, 60, 120, 180, 240):
        raise ValueError("住宿激励预算必须为 60 的倍数且不超过 240")
    if not 40 <= merged["hotel_click_ms"] <= 400:
        raise ValueError("hotel_click_ms 必须在 40–400 毫秒之间")
    if merged["hotel_claim"] and merged["hotel_budget"] <= 0:
        raise ValueError("已开启领取住宿激励，但预算为 0")
    required = ("auto_combat", "hotel_start", "hotel_route", "hotel_return")
    missing = [HOTEL_LABELS[k] for k in required if not merged[k]]
    if missing:
        raise ValueError("旅馆无人值守需要开启：" + "、".join(missing))
    return merged


def _tail(path: Path, limit: int = 1800) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
    return text[-limit:]


def _focus_twin_game() -> tuple[bool, str]:
    """Bring the current-session game to the foreground for the hotel engine.

    The prior step (for example our sp.start) can finish with the RDP desktop
    focused.  The upstream foreground rechecks then refuse every action and
    ``background=true`` expects the game to be unfocused, so neither mode
    works until the game window is activated.  The twin agent's existing
    focus-game operation is the reliable same-session way to do that.
    """
    url = f"http://127.0.0.1:{AGENT_PORT}/focus-game"
    req = urllib.request.Request(url, method="POST", data=b"")
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            answer = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return False, f"无法请求把命中会话的游戏切到前台：{type(exc).__name__}: {exc}"
    if not isinstance(answer, dict) or not answer.get("ok"):
        return False, "无法把游戏窗口切到前台：" + str(
            answer.get("detail") if isinstance(answer, dict) else answer
        )
    return True, str(answer.get("detail") or "已切到游戏前台")


def _clear_abandoned_hotel_queue(log_path: Path | None = None) -> tuple[bool, str]:
    """Clear only a previously failed single-hotel queue from the bridge.

    A headless hotel failure leaves the standalone Journal active (so a later
    ``-t hotel`` says to continue/skip a queue).  We may reset that only when
    it is clearly a hotel-only attempt with no unverified spending.  Other
    queues, billing pending, or rotations are left untouched.
    """
    if not _ELS_QUEUE_FILE.is_file():
        return True, ""
    try:
        state = json.loads(_ELS_QUEUE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return False, f"独立旅馆引擎的队列文件无法读取：{exc}"
    if not isinstance(state, dict):
        return False, "独立旅馆引擎的队列文件格式异常"
    pending = list(state.get("pending") or [])
    active = str(state.get("active") or "")
    if not pending and not active:
        return True, ""
    accounts = state.get("accounts") if isinstance(state.get("accounts"), dict) else {}
    if accounts.get("pending") is not None:
        return False, "独立旅馆引擎有未核对的消费记录，请先在它的计划任务中核对，不能自动清除"
    if (pending == ["hotel"] and active in ("", "hotel")
            and not state.get("extra") and not state.get("rotation")
            and not state.get("timed_rotation")):
        backup = _ELS_QUEUE_FILE.with_name("queue.before-platform-retry.json")
        try:
            backup.write_bytes(_ELS_QUEUE_FILE.read_bytes())
            state["pending"] = []
            state["active"] = ""
            state["exit_from"] = ""
            _ELS_QUEUE_FILE.write_text(
                json.dumps(state, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError as exc:
            return False, f"无法清除上次旅馆失败留下的队列挂起：{exc}"
        if log_path is not None:
            try:
                with log_path.open("a", encoding="utf-8") as log:
                    log.write("MGA bridge: cleared previous failed hotel-only queue state "
                              f"(backup: {backup.name})\n")
            except OSError:
                pass
        return True, "已清除上次旅馆失败留下的挂起队列"
    return False, "独立旅馆引擎还有其它未完成队列；请先在它的界面处理，平台不会自动清除"


def adapt_foreground_latency(text: str) -> tuple[str, bool]:
    """Host adaptation: allow a foreground OCR observation to be acted on.

    On this RDP/twin host the standalone worker typically takes 0.5–2.3 s
    between grabbing a frame and re-validating it.  v0.2.27 re-opens the
    capture at >=0.4 s and compares pixels again; idle animation then makes
    its own freshly recognized door fail "new frame verification", so it
    never sends the movement.  (The initial NAV_RECHECK_MAX deadline is
    raised separately in adapt_route_latency.)  Here treat a foreground
    observation younger than 5 s as current instead of doing the stricter
    >0.4 s second-pixel comparison.  This is applied only to our local
    vendored copy, only when the exact original line is still present, and
    is idempotent.
    """
    if _HOTEL_TTL_ADAPTED in text:
        return text, False
    if _HOTEL_TTL_PREVIOUS in text:
        return text.replace(_HOTEL_TTL_PREVIOUS, _HOTEL_TTL_ADAPTED), True
    if text.count(_HOTEL_TTL_ORIGINAL) != 1:
        raise HotelBridgeError("Els00Qan worker.py 的 HOTEL_ACTION_TTL 版本不匹配，未自动补丁")
    return text.replace(_HOTEL_TTL_ORIGINAL, _HOTEL_TTL_ADAPTED), True


def adapt_route_latency(text: str) -> tuple[str, bool]:
    """Raise the hard pre-action observation deadline for the same slow host.

    The first grapple-door recognition took 2265 ms here (upstream limit
    2000 ms), so it never got to its foreground verification.  5 s keeps a
    bounded frame age while allowing the measured RDP OCR latency.
    """
    if _NAV_RECHECK_ADAPTED in text:
        return text, False
    if _NAV_RECHECK_PREVIOUS in text:
        return text.replace(_NAV_RECHECK_PREVIOUS, _NAV_RECHECK_ADAPTED), True
    if text.count(_NAV_RECHECK_ORIGINAL) != 1:
        raise HotelBridgeError("Els00Qan hotel_route.py 的 NAV_RECHECK_MAX 版本不匹配，未自动补丁")
    return text.replace(_NAV_RECHECK_ORIGINAL, _NAV_RECHECK_ADAPTED), True


def adapt_foreground_frame_gates(text: str) -> tuple[str, bool]:
    """Use the same 5 s host budget at the remaining two foreground gates.

    The first post-battle attempt exposed another independent gate:
    worker.py discarded every non-navigation action older than 0.85 s
    (and PAUSE_LABEL recovery actions older than 0.8 s) before the hotel
    freshness check at HOTEL_ACTION_TTL.  On this slow host that made the
    recovery's PAUSE_LABEL action loop forever without ever sending Esc.
    Apply the measured foreground budget to the hotel branch only; other
    tasks keep the upstream limits.  Exact-string and idempotent.
    """
    changed = False
    for original, adapted in (
        (_HOTEL_FRAME_GATE_ORIGINAL, _HOTEL_FRAME_GATE_ADAPTED),
        (_HOTEL_CARD_GATE_ORIGINAL, _HOTEL_CARD_GATE_ADAPTED),
        (_HOTEL_RECOVERY_LIMIT_ORIGINAL, _HOTEL_RECOVERY_LIMIT_ADAPTED),
    ):
        if adapted in text:
            continue
        if text.count(original) != 1:
            raise HotelBridgeError("Els00Qan worker.py 的前台帧龄门版本不匹配，未自动补丁")
        text = text.replace(original, adapted, 1)
        changed = True
    return text, changed


def adapt_recovery_budgets(text: str) -> tuple[str, bool]:
    """Give the OCR-paced door recovery enough time for several observations.

    Detail log from run 20261227-162425-98818fe8: after the first room-2
    reload, one observation was 7141 ms old; the stock 10 s search timeout
    fired after a single attempted action.  With 5–8 s/capture, the stock
    20 s crossing budget also elapsed after only a few frames.  Scale the
    time-based recovery budget (not the step/loop counts) to generous values:
    with TTL5 and the 1.25 s turn settle, the engine actually converged on
    the normal door and walked in room 2 but was cut off at 120 s while
    still making correct, small turn alignments.  The next budget is
    120 s search / 420 s crossing / 600 s extended limit.
    """
    if _RECOVERY_BUDGETS_ADAPTED in text:
        return text, False
    if _RECOVERY_BUDGETS_PREVIOUS in text:
        return text.replace(_RECOVERY_BUDGETS_PREVIOUS, _RECOVERY_BUDGETS_ADAPTED), True
    if text.count(_RECOVERY_BUDGETS_ORIGINAL) != 1:
        raise HotelBridgeError("Els00Qan hotel_resume.py 的恢复超时常量版本不匹配，未自动补丁")
    return text.replace(_RECOVERY_BUDGETS_ORIGINAL, _RECOVERY_BUDGETS_ADAPTED), True


def adapt_turn_settle(text: str) -> tuple[str, bool]:
    """Let camera inertia finish before reading the next door position.

    Detail log 20261227-164228-0cd2c9cc: after a 730-unit turn, the door
    marker kept changing for 1.5–2 s on this host; a frame taken immediately
    after the turn reported the old point or lost the marker, preventing the
    new v0.2.28 optical gain from getting repeated consistent samples.  Wait
    1.25 s after a turn (v0.2.28 originally 0.06/0.10 s).
    """
    if _TURN_SETTLE_ADAPTED in text:
        return text, False
    if text.count(_TURN_SETTLE_ORIGINAL) != 1:
        raise HotelBridgeError("Els00Qan hotel_route.py 的转镜等待版本不匹配，未自动补丁")
    return text.replace(_TURN_SETTLE_ORIGINAL, _TURN_SETTLE_ADAPTED), True


def adapt_uncover_limit(text: str) -> tuple[str, bool]:
    """Allow enough side-steps to uncover the door on a low-sensitivity camera.

    With the 1.25 s settle wait, the run 20261227-164841-f58e530a performed
    exactly three left side-steps (16:49:17, :35, :52) and then stopped with
    “侧移后战斗门仍被遮挡”.  The first screenshots after those steps show the
    normal battle door clearly again, so the low-sensitivity camera needs
    more than the stock three uncover probes before alignment can continue.
    """
    if _UNCOVER_LIMIT_ADAPTED in text:
        return text, False
    if text.count(_UNCOVER_LIMIT_ORIGINAL) != 1:
        raise HotelBridgeError("Els00Qan hotel_route.py 的 UNCOVER_LIMIT 版本不匹配，未自动补丁")
    return text.replace(_UNCOVER_LIMIT_ORIGINAL, _UNCOVER_LIMIT_ADAPTED), True


def adapt_cross_window(text: str) -> tuple[str, bool]:
    """Keep the after-walk final-door opportunity open across our settle wait.

    In run 20261227-165903-00bcb968, after the final walk at 17:03:46 the
    door marker was 456,75; the engine spent a 1.25 s settle wait plus OCR
    time on a last tiny turn_left, then lost the crest at 17:03:54.  The
    stock cross_until expired at walk+1.35 s, so it sat in “等待房间状态”
    while standing inside the open door.  One extra W (sent manually to
    diagnose) started the room-2 battle immediately.  Widen only this
    post-walk final-step permission to 10 s; the name is still 'cross' and
    is cleared as soon as the one unmarked step is delivered.
    """
    if _CROSS_WINDOW_ADAPTED in text:
        return text, False
    if text.count(_CROSS_WINDOW_ORIGINAL) != 1:
        raise HotelBridgeError("Els00Qan hotel_route.py 的 cross_until 版本不匹配，未自动补丁")
    return text.replace(_CROSS_WINDOW_ORIGINAL, _CROSS_WINDOW_ADAPTED), True


def adapt_lobby_door_ocr(text: str) -> tuple[str, bool]:
    """Do not lose the door objective when a bright close-up drops its template.

    After the walk at 17:24 in run 20261227-170859-aef0e1e4, the progress-5
    view still showed “选择一扇门进入下一间” plus the 战斗 crest at the
    open door, but room(g) returned 'lobby' and room_objective never tried
    its OCR/door fallback.  The worker then logged “等待房间交互 · 等待
    手动操作” indefinitely; a manual forward step reached the combat prompt.
    Run the same OCR/door fallback also for stage=='lobby'.  The following
    code still requires exact progress/tier text and door_objective, and a
    genuine lobby's start prompt remains handled exactly as before.
    """
    if _LOBBY_DOOR_OCR_ADAPTED in text:
        return text, False
    if text.count(_LOBBY_DOOR_OCR_ORIGINAL) != 1:
        raise HotelBridgeError("Els00Qan hotel.py 的 room_objective 版本不匹配，未自动补丁")
    return text.replace(_LOBBY_DOOR_OCR_ORIGINAL, _LOBBY_DOOR_OCR_ADAPTED), True


def _ensure_foreground_latency_adaptation() -> str:
    if not _ELS_WORKER_FILE.is_file():
        raise HotelBridgeError("找不到 Els00Qan worker.py")
    text = _ELS_WORKER_FILE.read_text(encoding="utf-8")
    patched, changed = adapt_foreground_latency(text)
    patched, gates_changed = adapt_foreground_frame_gates(patched)
    changed = changed or gates_changed
    if changed:
        _ELS_WORKER_FILE.write_text(patched, encoding="utf-8")
    route = _ELS_ROUTE_FILE.read_text(encoding="utf-8") if _ELS_ROUTE_FILE.is_file() else ""
    route_patched, route_changed = adapt_route_latency(route) if route else (route, False)
    if route_patched:
        route_patched, settle_changed = adapt_turn_settle(route_patched)
        route_patched, uncover_changed = adapt_uncover_limit(route_patched)
        route_patched, cross_changed = adapt_cross_window(route_patched)
        route_changed = route_changed or settle_changed
        route_changed = route_changed or uncover_changed
        route_changed = route_changed or cross_changed
    if route_changed:
        _ELS_ROUTE_FILE.write_text(route_patched, encoding="utf-8")
    hotel = _ELS_HOTEL_FILE.read_text(encoding="utf-8") if _ELS_HOTEL_FILE.is_file() else ""
    hotel_patched, hotel_changed = adapt_lobby_door_ocr(hotel) if hotel else (hotel, False)
    if hotel_changed:
        _ELS_HOTEL_FILE.write_text(hotel_patched, encoding="utf-8")
    resume_file = ELS_OK_SP_WORKING_DIR / "src" / "hotel_resume.py"
    resume = resume_file.read_text(encoding="utf-8") if resume_file.is_file() else ""
    resume_patched, resume_changed = adapt_recovery_budgets(resume) if resume else (resume, False)
    if resume_changed:
        resume_file.write_text(resume_patched, encoding="utf-8")
    return (
        "已应用前台 OCR 延迟适配"
        if changed or route_changed or resume_changed or hotel_changed
        else "前台 OCR 延迟适配已在位"
    )


def run_hotel(
    step: dict[str, Any],
    prefix: Path,
    stop_flag: Path,
    settings: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Run the standalone hotel task as the platform's ``sp.hotel`` step."""
    version = installed_hotel_version()
    app_py = ELS_OK_SP_WORKING_DIR / "app.py"
    if not ELS_OK_SP_PYTHON.is_file() or not app_py.is_file():
        return "failed", "未安装 Els00Qan/ok-sp 旅馆引擎（.tools/Els-OK-SP/ok-sp）。"

    settings_path = ELS_OK_SP_WORKING_DIR / HOTEL_SETTINGS_FILE
    log_path = prefix.with_suffix(".log")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        adaptation = _ensure_foreground_latency_adaptation()
    except HotelBridgeError as exc:
        return "failed", str(exc)
    clear_ok, clear_detail = _clear_abandoned_hotel_queue(log_path)
    if not clear_ok:
        return "failed", clear_detail
    focused, focus_detail = _focus_twin_game()
    if not focused:
        return "failed", focus_detail
    try:
        existing = json.loads(settings_path.read_text(encoding="utf-8"))
        if not isinstance(existing, dict):
            existing = {}
    except (OSError, ValueError):
        existing = {}
    try:
        hotel_cfg = effective_settings(existing, step.get("config_overrides") or {})
    except ValueError as exc:
        return "failed", f"旅馆配置无效：{exc}"

    # Keep unrelated GUI settings.  The package ignores wrong-typed unknown
    # values on load; these known rows have already been validated above.
    merged = dict(existing)
    merged.update(hotel_cfg)
    merged["combat_mode"] = "simple"
    settings_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")

    budget = int(hotel_cfg["hotel_budget"]) if hotel_cfg["hotel_claim"] else 0
    args = [
        str(ELS_OK_SP_PYTHON),
        "-X", "utf8",
        str(app_py),
        "--headless",
        "-t", "hotel",
        "--budget", str(budget),
    ]
    env = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "PYTHONUSERBASE",
                "VIRTUAL_ENV", "CONDA_PREFIX"):
        env.pop(key, None)
    env.update(
        PYTHONIOENCODING="utf-8",
        PYTHONUNBUFFERED="1",
        PYTHONNOUSERSITE="1",
        OK_DISABLE_PYAPPIFY="1",
        MGA_HOTEL_DETAIL="1",  # portable app.py starts its rotating runtime/detail.log
    )
    try:
        with log_path.open("ab") as log:
            log.write(
                ("\n=== sp.hotel / Els00Qan ok-sp " + version + " ===\n"
                 f"hotel_level={hotel_cfg['hotel_level']} difficulty={hotel_cfg['hotel_difficulty']} "
                 f"mode={hotel_cfg['hotel_mode']} "
                 f"claim={hotel_cfg['hotel_claim']} budget={budget} background={hotel_cfg['background']}"
                 + f" adaptation={adaptation}"
                 + f" focus={focus_detail}"
                 + (f" ({clear_detail})" if clear_detail else "") + "\n").encode("utf-8")
            )
            log.flush()
            proc = subprocess.Popen(
                args,
                cwd=ELS_OK_SP_WORKING_DIR,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            deadline = time.monotonic() + float(step.get("timeout_sec") or 3600)
            stopped = False
            timed_out = False
            while proc.poll() is None:
                if stop_flag.is_file():
                    stopped = True
                    proc.terminate()
                    try:
                        proc.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    break
                if time.monotonic() >= deadline:
                    timed_out = True
                    proc.terminate()
                    try:
                        proc.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    break
                time.sleep(0.3)
            code = proc.returncode
    except Exception as exc:
        return "failed", f"启动 Els00Qan 旅馆引擎失败：{type(exc).__name__}: {exc}"

    if stopped:
        return "cancelled", "希尔伯特旅馆自动化已收到停止请求。"
    if timed_out:
        return "failed", f"希尔伯特旅馆自动化超过 {step.get('timeout_sec')} 秒超时，详见 {log_path.name}。"
    if code == 0:
        if hotel_cfg["hotel_claim"]:
            return "completed", f"希尔伯特旅馆已完成并返回大世界；住宿激励预算 {budget} 点，详见日志。"
        return "completed", "希尔伯特旅馆已完成并返回大世界；未开启住宿激励领取，不消耗预算。"
    tail = _tail(log_path, 1000).replace("\r", " ").replace("\n", " | ")
    return "failed", f"希尔伯特旅馆自动化退出码 {code}：{tail or '详见日志'}"
