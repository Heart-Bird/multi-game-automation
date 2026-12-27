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
from pathlib import Path
from typing import Any

from app.core.paths import (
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
_HOTEL_TTL_ORIGINAL = "HOTEL_ACTION_TTL=.4"
_HOTEL_TTL_ADAPTED = "HOTEL_ACTION_TTL=5.0  # MGA-HOTEL-ADAPTATION: host OCR latency"
_NAV_RECHECK_ORIGINAL = "NAV_RECHECK_MAX=2.0"
_NAV_RECHECK_ADAPTED = "NAV_RECHECK_MAX=5.0  # MGA-HOTEL-ADAPTATION: host OCR latency"

# These are the standalone package's own setting names.  Only the fields
# needed for the headless hotel task are exposed as platform controls.
HOTEL_DEFAULTS: dict[str, Any] = {
    # The twin-session game is expected to stay in the foreground.  The
    # standalone default background=True makes its safety recheck expect the
    # game *not* to be foreground; keep this false here.
    "background": False,
    "hotel_level": "辉煌岁月层级",
    "hotel_difficulty": 0,
    "hotel_team": 0,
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
    "background": "默认关闭：本平台分身运行期间让游戏保持前台；关闭后台模式，过门复核才会按前台输入工作。开启后台模式时必须让游戏退到后台且不要最小化。",
    "hotel_level": "可选择已解锁的层级；默认辉煌岁月层级。未解锁或无法确认时不会入住。",
    "hotel_difficulty": "0 为沿用游戏当前难度；也可固定 I–V。",
    "hotel_team": "只在队伍四个位置全空时生效；已有队伍保留当前编队。指定队伍不可用时停止。",
    "auto_combat": "无人值守必需。旅馆固定使用游戏简化模式战斗。",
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
    if text.count(_NAV_RECHECK_ORIGINAL) != 1:
        raise HotelBridgeError("Els00Qan hotel_route.py 的 NAV_RECHECK_MAX 版本不匹配，未自动补丁")
    return text.replace(_NAV_RECHECK_ORIGINAL, _NAV_RECHECK_ADAPTED), True


def _ensure_foreground_latency_adaptation() -> str:
    if not _ELS_WORKER_FILE.is_file():
        raise HotelBridgeError("找不到 Els00Qan worker.py")
    text = _ELS_WORKER_FILE.read_text(encoding="utf-8")
    patched, changed = adapt_foreground_latency(text)
    if changed:
        _ELS_WORKER_FILE.write_text(patched, encoding="utf-8")
    route = _ELS_ROUTE_FILE.read_text(encoding="utf-8") if _ELS_ROUTE_FILE.is_file() else ""
    route_patched, route_changed = adapt_route_latency(route) if route else (route, False)
    if route_changed:
        _ELS_ROUTE_FILE.write_text(route_patched, encoding="utf-8")
    return "已应用前台 OCR 延迟适配" if changed or route_changed else "前台 OCR 延迟适配已在位"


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
    )
    try:
        with log_path.open("ab") as log:
            log.write(
                ("\n=== sp.hotel / Els00Qan ok-sp " + version + " ===\n"
                 f"hotel_level={hotel_cfg['hotel_level']} difficulty={hotel_cfg['hotel_difficulty']} "
                 f"claim={hotel_cfg['hotel_claim']} budget={budget} background={hotel_cfg['background']}"
                 + f" adaptation={adaptation}"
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
