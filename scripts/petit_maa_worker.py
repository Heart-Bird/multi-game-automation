"""Headless MaaPetit worker executed inside the Windows Child Session.

Runs using MaaPetit's bundled Python (`E:\\myproject\\multi-game-automation\\.tools\\MaaPetit\\python\\python.exe`)
with zero GUI windows opened.
"""

from __future__ import annotations

import ctypes
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

if isinstance(sys.stdout, io.TextIOWrapper):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if isinstance(sys.stderr, io.TextIOWrapper):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MAAPETIT_DIR = PROJECT_ROOT / ".tools" / "MaaPetit"
MAAFW_DIR = MAAPETIT_DIR / "maafw"
NODE_CONFIGS_DIR = MAAPETIT_DIR / "config" / "node_defaults"
BACKEND_DIR = PROJECT_ROOT / "backend"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if MAAFW_DIR.is_dir() and not os.environ.get("MAAFW_BINARY_PATH"):
    os.environ["MAAFW_BINARY_PATH"] = str(MAAFW_DIR)

GAME_CLASS_RE = re.compile(r"^(UnityWndClass|UnrealWindow)$")
GAME_TITLE_RE = re.compile(r"^\s*(Petit\s*Planet|星布谷地)\s*$")
GAME_EXE_NAMES = {"petitplanet.exe"}

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def write_result(path: Path, status: str, detail: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"status": status, "detail": detail}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _current_session_id() -> int:
    sid = ctypes.c_uint32(0)
    ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid))
    return int(sid.value)


def _pid_session_id(pid: int) -> int | None:
    sid = ctypes.c_uint32(0)
    if ctypes.windll.kernel32.ProcessIdToSessionId(int(pid), ctypes.byref(sid)):
        return int(sid.value)
    return None


def _resolve_game_exe(configured: str) -> str:
    raw = (configured or "").strip().strip('"')
    if raw:
        p = Path(raw)
        if p.is_file():
            return str(p)
        if p.is_dir():
            cand = p / "PetitPlanet.exe"
            if cand.is_file():
                return str(cand)
            cand2 = p / "games" / "PetitPlanet Game" / "PetitPlanet.exe"
            if cand2.is_file():
                return str(cand2)
    for cand in (
        Path(r"E:\Games\miHoYo Launcher\games\PetitPlanet Game\PetitPlanet.exe"),
        Path(r"D:\Program Files\miHoYo Launcher\games\PetitPlanet Game\PetitPlanet.exe"),
        Path(r"C:\Program Files\miHoYo Launcher\games\PetitPlanet Game\PetitPlanet.exe"),
        Path(r"D:\Games\miHoYo Launcher\games\PetitPlanet Game\PetitPlanet.exe"),
    ):
        if cand.is_file():
            return str(cand)
    return raw


def _run_start_game(stop_flag: Path | None) -> tuple[str, str]:
    game_path = _resolve_game_exe(os.environ.get("MAA_PETIT_GAME_PATH", ""))
    timeout_sec = int(os.environ.get("MAA_PETIT_START_TIMEOUT", "600") or "600")
    timeout_sec = max(60, min(900, timeout_sec))

    opts: dict[str, Any] = {
        "StartGameProgram": {"path": game_path},
        "StartGameTimeout": {"seconds": timeout_sec},
    }
    log(f"正在通过 MaaPetit 启动星布谷地（path={game_path or '自动识别'}，超时 {timeout_sec}s）...")

    startup_dir = MAAPETIT_DIR / "logs" / "startup"
    before = {p.name for p in startup_dir.glob("*-launch.json")} if startup_dir.is_dir() else set()

    proc = subprocess.Popen(
        [sys.executable, "-u", "-m", "maapetit.agent.start_game", json.dumps(opts, ensure_ascii=False)],
        cwd=str(MAAPETIT_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=CREATE_NO_WINDOW,
    )

    deadline = time.monotonic() + timeout_sec + 30
    while proc.poll() is None:
        if stop_flag and stop_flag.exists():
            proc.terminate()
            return "cancelled", "已停止启动星布谷地。"
        if time.monotonic() > deadline:
            proc.kill()
            return "failed", f"启动星布谷地超过 {timeout_sec} 秒超时。"
        time.sleep(0.5)

    out = proc.stdout.read() if proc.stdout else ""
    if out.strip():
        for line in out.strip().splitlines()[-30:]:
            log(f"[start_game] {line}")

    latest_report: dict[str, Any] = {}
    if startup_dir.is_dir():
        new_files = sorted(
            (p for p in startup_dir.glob("*-launch.json") if p.name not in before),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if new_files:
            try:
                latest_report = json.loads(new_files[0].read_text(encoding="utf-8"))
            except Exception:
                pass

    if proc.returncode == 0:
        already = latest_report.get("already_running")
        return "completed", "星布谷地已在运行并准备就绪。" if already else "已启动星布谷地并进入游戏。"

    reason = latest_report.get("reason") or f"启动失败（退出码 {proc.returncode}）"
    return "failed", str(reason)


def _run_close_game() -> tuple[str, str]:
    my_sid = _current_session_id()
    log(f"正在关闭当前分身会话 ({my_sid}) 中的星布谷地进程...")

    # Try enumerating processes via ctypes / tasklist (bundled python may not have psutil)
    pids: list[int] = []
    try:
        proc = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq PetitPlanet.exe", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
            timeout=15,
        )
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line or "PetitPlanet.exe" not in line:
                continue
            parts = [p.strip().strip('"') for p in line.split(",")]
            if len(parts) >= 2 and parts[1].isdigit():
                pid = int(parts[1])
                if _pid_session_id(pid) == my_sid:
                    pids.append(pid)
    except Exception as exc:
        log(f"查询进程失败：{exc}")

    if not pids:
        return "completed", "当前分身中未运行星布谷地。"

    # Graceful WM_CLOSE first
    WM_CLOSE = 0x0010
    user32 = ctypes.windll.user32
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    pid_set = set(pids)

    def _cb(hwnd, _):
        wpid = ctypes.c_uint32(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
        if int(wpid.value) in pid_set:
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        return True

    user32.EnumWindows(EnumWindowsProc(_cb), 0)
    time.sleep(3.0)

    # Force terminate any remaining target pids in our session
    for pid in pids:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            creationflags=CREATE_NO_WINDOW,
            timeout=15,
        )
    return "completed", f"已关闭星布谷地（{len(pids)} 个进程）。"


def _find_petit_window():
    from maa.toolkit import Toolkit

    windows = Toolkit.find_desktop_windows()
    for w in windows:
        cls = getattr(w, "class_name", "") or ""
        title = getattr(w, "window_name", "") or ""
        if GAME_CLASS_RE.match(cls) and GAME_TITLE_RE.match(title):
            return w
    return None


def _ensure_game_foreground(hwnd: int) -> bool:
    """Bring the Petit Planet game window to foreground inside the child session."""
    from maapetit.agent.start_game import focus_window

    if focus_window(hwnd):
        return True
    # Fallback: tap ALT key once to unlock Windows foreground lock, then retry
    try:
        user32 = ctypes.windll.user32
        VK_MENU = 0x12
        KEYEVENTF_KEYUP = 0x0002
        user32.keybd_event(VK_MENU, 0, 0, 0)
        time.sleep(0.03)
        user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.05)
    except Exception:
        pass
    return bool(focus_window(hwnd))


def _start_message_tailer(agent_pid: int, done_evt: threading.Event) -> threading.Thread:
    msg_dir = MAAPETIT_DIR / "debug" / "messages"

    def _run() -> None:
        offset = 0
        target: Path | None = None
        while not done_evt.is_set():
            if target is None and msg_dir.is_dir():
                matches = sorted(msg_dir.glob(f"*-{agent_pid}.log"), key=lambda p: p.stat().st_mtime, reverse=True)
                if matches:
                    target = matches[0]
            if target is not None and target.is_file():
                try:
                    with target.open("r", encoding="utf-8", errors="replace") as fp:
                        fp.seek(offset)
                        for line in fp:
                            line = line.strip()
                            if not line:
                                continue
                            try:
                                item = json.loads(line)
                                text = item.get("display") or item.get("message")
                                if text and text != "MaaPetit ready":
                                    log(f"[MaaPetit] {text}")
                            except Exception:
                                log(f"[MaaPetit] {line}")
                        offset = fp.tell()
                except Exception:
                    pass
            done_evt.wait(0.6)

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    return t


def _run_maa_task(task_key: str, overrides: dict[str, Any], stop_flag: Path | None) -> tuple[str, str]:
    from app.adapters.introspect_petit import compile_petit_pipeline_override, load_petit_interface
    from maa.agent_client import AgentClient
    from maa.controller import Win32Controller
    from maa.define import MaaWin32InputMethodEnum, MaaWin32ScreencapMethodEnum
    from maa.resource import Resource
    from maa.tasker import Tasker
    from maa.toolkit import Toolkit

    iface = load_petit_interface(MAAPETIT_DIR)
    if iface["version"] == "not-installed":
        return "failed", f"未找到 MaaPetit：{MAAPETIT_DIR}"

    # Merge saved node defaults + per-flow overrides
    effective: dict[str, Any] = {}
    node_cfg_file = NODE_CONFIGS_DIR / f"{task_key}.json"
    if node_cfg_file.is_file():
        try:
            saved = json.loads(node_cfg_file.read_text(encoding="utf-8-sig"))
            if isinstance(saved, dict):
                effective.update(saved)
        except Exception:
            pass
    effective.update(overrides or {})

    entry, pipeline_override = compile_petit_pipeline_override(iface, task_key, effective)
    log(f"准备执行 MaaPetit 任务：{task_key} (entry={entry})")
    if pipeline_override:
        log(f"编译后的参数覆写：{json.dumps(pipeline_override, ensure_ascii=False)[:600]}")

    Toolkit.init_option(str(MAAPETIT_DIR))
    debug_dir = MAAPETIT_DIR / "debug"
    debug_dir.mkdir(parents=True, exist_ok=True)
    Tasker.set_log_dir(str(debug_dir))

    win = _find_petit_window()
    if not win:
        return "failed", "未找到《星布谷地》游戏窗口，请先运行「打开星布谷地」步骤。"

    log(f"已定位游戏窗口：hwnd={win.hwnd} class={win.class_name} title={win.window_name}")
    if _ensure_game_foreground(int(win.hwnd)):
        log("已将《星布谷地》窗口切换至分身前台。")
    else:
        log("警告：未能确认《星布谷地》已获前台焦点，尝试继续执行。")

    screencap_candidates = [
        ("FramePool", MaaWin32ScreencapMethodEnum.FramePool),
        ("DXGI_DesktopDup_Window", MaaWin32ScreencapMethodEnum.DXGI_DesktopDup_Window),
        ("ScreenDC", MaaWin32ScreencapMethodEnum.ScreenDC),
        ("PrintWindow", MaaWin32ScreencapMethodEnum.PrintWindow),
    ]
    controller = None
    for sc_name, sc_enum in screencap_candidates:
        try:
            ctrl = Win32Controller(
                win.hwnd,
                screencap_method=sc_enum,
                mouse_method=MaaWin32InputMethodEnum.Seize,
                keyboard_method=MaaWin32InputMethodEnum.Seize,
            )
            ctrl.set_screenshot_target_short_side(720)
            if ctrl.post_connection().wait().succeeded:
                log(f"Win32Controller 连接成功（截屏方式：{sc_name}，键鼠：Seize）")
                controller = ctrl
                break
        except Exception as exc:
            log(f"截屏方式 {sc_name} 尝试失败：{exc}")

    if controller is None:
        return "failed", "连接《星布谷地》窗口失败（所有截屏方式均不可用）。"

    resource = Resource()
    res_dir = MAAPETIT_DIR / "resource"
    if not resource.post_bundle(str(res_dir)).wait().succeeded:
        return "failed", f"加载 MaaPetit 资源包失败：{res_dir}"
    log("MaaPetit 资源包加载完成。")

    client = AgentClient()
    client.bind(resource)
    agent_entry = (
        [str(Path(__file__).with_name("flow_pause_hooks.py"))]
        if stop_flag and os.environ.get("MGA_FLOW_RUN_DIR")
        else ["-m", "maapetit.agent"]
    )
    agent_proc = subprocess.Popen(
        [sys.executable, "-u", *agent_entry, client.identifier],
        cwd=str(MAAPETIT_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=CREATE_NO_WINDOW,
    )

    done_evt = threading.Event()
    tailer = _start_message_tailer(agent_proc.pid, done_evt)

    try:
        connected = False
        for _ in range(30):
            if agent_proc.poll() is not None:
                break
            if client.connect():
                connected = True
                break
            time.sleep(0.5)

        if not connected:
            err_tail = ""
            if agent_proc.stdout and agent_proc.poll() is not None:
                err_tail = agent_proc.stdout.read()[-400:]
            return "failed", f"连接 MaaPetit Agent 失败。{err_tail}".strip()

        log("MaaPetit Agent 已连接，开始执行任务...")
        tasker = Tasker()
        if not tasker.bind(resource, controller):
            return "failed", "绑定 MaaFramework Tasker 失败。"

        job = tasker.post_task(entry, pipeline_override or {})
        cancelled = False
        while not job.done:
            if stop_flag and stop_flag.exists():
                log("收到停止信号，正在中止 MaaPetit 任务...")
                tasker.post_stop().wait()
                cancelled = True
                break
            time.sleep(0.4)

        if cancelled:
            return "cancelled", "已停止任务。"
        if job.succeeded:
            return "completed", f"任务 {task_key} 执行完成。"
        return "failed", f"任务 {task_key} 执行未通过（状态：{getattr(job, 'status', 'failed')}）。"
    finally:
        done_evt.set()
        tailer.join(timeout=1.5)
        try:
            client.disconnect()
        except Exception:
            pass
        if agent_proc.poll() is None:
            agent_proc.terminate()
            try:
                agent_proc.wait(timeout=5)
            except Exception:
                agent_proc.kill()


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: petit_maa_worker.py <task_key> <result_json> [overrides_json]", file=sys.stderr)
        return 2

    task_key = sys.argv[1].strip()
    result_path = Path(sys.argv[2]).resolve()
    overrides: dict[str, Any] = {}
    if len(sys.argv) >= 4 and sys.argv[3]:
        ov_path = Path(sys.argv[3])
        if ov_path.is_file():
            overrides = json.loads(ov_path.read_text(encoding="utf-8-sig"))

    stop_env = os.environ.get("MAA_STOP_FLAG", "").strip()
    stop_flag = Path(stop_env) if stop_env else None

    try:
        if task_key == "petit.start":
            status, detail = _run_start_game(stop_flag)
        elif task_key == "petit.close":
            status, detail = _run_close_game()
        else:
            status, detail = _run_maa_task(task_key, overrides, stop_flag)
    except Exception as exc:
        log(f"执行异常：{type(exc).__name__}: {exc}")
        status, detail = "failed", f"{type(exc).__name__}: {exc}"

    write_result(result_path, status, detail)
    log(f"结果：{status} - {detail}")
    return 0 if status == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
