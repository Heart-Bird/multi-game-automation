"""Directly launch Silver Palace without the official launcher.

The game verifies a launch token created by ``SilverPalaceLauncherCN.exe`` in
local shared memory.  A plain ``SilverPalaceClient-Win64-Shipping.exe`` launch
therefore exits silently a few seconds after start.  This module reproduces the
launcher's local handshake and then lets ok-script's normal startup flow wait
for the game window.

The handshake format is based on WGecy/SilverPalaceQuickLaunch (MIT):
https://github.com/WGecy/SilverPalaceQuickLaunch
"""
from __future__ import annotations

import base64
import ctypes
import json
import os
import shlex
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass
from ctypes import wintypes

from ok import Logger
from ok.core.events import communicate
from ok.core.icons import Icon
from ok.util.config import ConfigOption

logger = Logger.get_logger(__name__)

SHIPPING_EXE_NAME = 'SilverPalaceClient-Win64-Shipping.exe'
GAME_ROOT_DIR = os.path.join('SilverPalace', 'Binaries', 'Win64', SHIPPING_EXE_NAME)
# A closing game process can linger for a few seconds after its window is gone.
# Wait for it to exit (then launch once) or for a starting window to appear
# (then restore it) instead of giving up or starting a duplicate process.
_RUNNING_GAME_RESTORE_GRACE = 20.0
_RUNNING_GAME_RESTORE_POLL = 0.25

GAME_PATH_KEY = 'Game Path'
AUTO_START_KEY = 'Auto Start When Game Window Is Ready'
game_launch_option = ConfigOption(
    'Game Launch',
    {GAME_PATH_KEY: '', AUTO_START_KEY: True},
    config_type={GAME_PATH_KEY: {'type': 'line_edit', 'minimum_width': 480, 'maximum_width': 800}},
    config_description={
        GAME_PATH_KEY: '《白银之城》SilverPalaceClient-Win64-Shipping.exe 或游戏根目录的完整路径；留空自动查找。',
        AUTO_START_KEY: '检测到游戏窗口可用（未最小化、未移出屏幕）时自动启动右上角的 ok-spa 总开关；关闭后只手动启动。',
    },
    icon=Icon.GAME,
)

# Mirrored from the official launcher handshake (see upstream project above).
_SECTION_SIZE = 0x800
_TICKET_TAIL = 'dnMwVTlKbzFJejNUcEVmblRPUkhtN0Vo'
_KEY = base64.b64decode('dnMwVTlKbzFJejNUcEVmblRPUkhtN0Vo')  # AES-192
_IV = base64.b64decode('MWFPUkZnNXRDMkFUNU1CTQ==')

PAGE_READWRITE = 0x04
FILE_MAP_ALL_ACCESS = 0x000F001F

_GAME_PATH_NOT_FOUND = (
    '无法启动《白银之城》：没有找到 SilverPalaceClient-Win64-Shipping.exe。'
    '请在 设置 → Game Launch → Game Path 填写游戏路径（Shipping.exe 或游戏根目录）。'
)
_GAME_PATH_INVALID = (
    '无法启动《白银之城》：设置中的 Game Path 无效：{path}。'
    '请填写 SilverPalaceClient-Win64-Shipping.exe 或游戏根目录。'
)


class QuickLaunchError(RuntimeError):
    """A launch could not be prepared or started; the message is user-facing."""


@dataclass(frozen=True)
class LaunchPlan:
    exe_path: str
    game_dir: str
    section_name: str
    payload: bytes
    key_arg: str

    @property
    def argv(self):
        return [self.exe_path, 'SilverPalace', '-Key=' + self.key_arg]


def _encrypt(data: bytes) -> bytes:
    """AES-CBC + PKCS7, then base64 (same as the official launcher)."""
    from cryptography.hazmat.primitives import padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    padder = padding.PKCS7(128).padder()
    padded = padder.update(data) + padder.finalize()
    encryptor = Cipher(algorithms.AES(_KEY), modes.CBC(_IV)).encryptor()
    cipher = encryptor.update(padded) + encryptor.finalize()
    return base64.b64encode(cipher)


def derive_game_dir(exe_path: str) -> str:
    """Return the install root from ``...\\SilverPalace\\Binaries\\Win64\\X.exe``."""
    directory = os.path.abspath(exe_path)
    for _ in range(4):
        directory = os.path.dirname(directory)
    return directory if os.path.isdir(directory) else os.path.dirname(os.path.abspath(exe_path))


def _find_shipping_in_dir(root: str, max_depth: int = 5) -> str | None:
    root = os.path.abspath(root)
    direct = (
        os.path.join(root, GAME_ROOT_DIR),
        os.path.join(root, SHIPPING_EXE_NAME),
    )
    for candidate in direct:
        if os.path.isfile(candidate):
            return candidate
    if not os.path.isdir(root):
        return None
    base_depth = root.rstrip('\\/').count(os.sep)
    for dirpath, dirnames, filenames in os.walk(root):
        if dirpath.count(os.sep) - base_depth >= max_depth:
            dirnames[:] = []
        for filename in filenames:
            if filename.casefold() == SHIPPING_EXE_NAME.casefold():
                return os.path.join(dirpath, filename)
    return None


def normalize_game_exe(raw: str | os.PathLike | None) -> str | None:
    """Accept the Shipping exe, the game root, or ``SilverPalaceClient.exe``."""
    if not raw:
        return None
    path = os.path.expandvars(os.path.expanduser(str(raw).strip().strip('"')))
    if not path:
        return None
    path = os.path.abspath(path)
    if os.path.isdir(path):
        return _find_shipping_in_dir(path)
    if not os.path.isfile(path):
        return None
    if os.path.basename(path).casefold() == SHIPPING_EXE_NAME.casefold():
        return path
    basename = os.path.basename(path).casefold()
    if basename in ('silverpalaceclient.exe', 'silverpalacelaunchercn.exe'):
        parent = os.path.dirname(path)
        return _find_shipping_in_dir(parent) or _find_shipping_in_dir(os.path.dirname(parent))
    return None


def running_game_exe() -> str | None:
    """Return the Shipping exe path of an already running game, if any."""
    try:
        import psutil
    except Exception:
        return None
    try:
        for process in psutil.process_iter(['name', 'exe']):
            info = process.info
            if (info.get('name') or '').casefold() == SHIPPING_EXE_NAME.casefold():
                exe = info.get('exe')
                if exe and os.path.isfile(exe):
                    return os.path.abspath(exe)
                return ''
    except Exception as e:
        logger.debug(f'failed to inspect running game process: {e}')
    return None


def is_game_running() -> bool:
    return running_game_exe() is not None


def _game_process_ids() -> set[int]:
    """Return the PIDs of running Silver Palace game processes."""
    pids: set[int] = set()
    try:
        import psutil
        for process in psutil.process_iter(['name', 'pid']):
            try:
                if (process.info.get('name') or '').casefold() == SHIPPING_EXE_NAME.casefold():
                    pids.add(process.info['pid'])
            except Exception:
                continue
    except Exception as e:
        logger.debug(f'failed to get game process ids: {e}')
    return pids


def find_game_window() -> int:
    """Return the game's top-level window even when it is minimized or hidden."""
    if os.name != 'nt':
        return 0
    pids = _game_process_ids()
    if not pids:
        return 0
    try:
        import win32gui
        import win32process
    except Exception as e:
        logger.debug(f'failed to import win32 window helpers: {e}')
        return 0
    candidates: list[tuple[int, int]] = []

    def collect(hwnd, _):
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid in pids:
                class_name = win32gui.GetClassName(hwnd)
                if class_name != 'ConsoleWindowClass':
                    candidates.append((0 if class_name == 'UnrealWindow' else 1, hwnd))
        except Exception:
            pass
        return True

    try:
        win32gui.EnumWindows(collect, None)
    except Exception as e:
        logger.debug(f'failed to enumerate game windows: {e}')
    candidates.sort()
    return candidates[0][1] if candidates else 0


def restore_game_window(*, quiet: bool = False) -> int:
    """Restore and bring the running game's window to the front; return its hwnd."""
    if os.name != 'nt':
        return 0
    try:
        import win32con
        import win32gui
    except Exception as e:
        logger.debug(f'failed to import win32 window helpers: {e}')
        return 0
    hwnd = find_game_window()
    if not hwnd:
        if not quiet:
            logger.warning('Silver Palace is running but its window could not be found')
        return 0
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        elif not win32gui.IsWindowVisible(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
        try:
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
            if win32gui.GetForegroundWindow() == hwnd:
                logger.info(f'restored the running Silver Palace window {hwnd}')
                return hwnd
        except Exception:
            pass
        # Windows blocks SetForegroundWindow from a background process unless it
        # recently received input; an Alt tap satisfies that rule in the session,
        # and toggling HWND_TOPMOST lifts the window above other windows.
        try:
            import win32api
            win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
            win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
        except Exception:
            pass
        flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW
        try:
            win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, flags)
            win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, flags)
        except Exception:
            pass
        win32gui.BringWindowToTop(hwnd)
        win32gui.SetForegroundWindow(hwnd)
        logger.info(f'restored the running Silver Palace window {hwnd}')
        return hwnd
    except Exception as e:
        if quiet:
            logger.debug(f'failed to restore the running game window: {e}')
        else:
            logger.error(f'failed to restore the running game window: {e}', e)
        return 0


def _registry_install_roots() -> list[str]:
    roots = []
    if os.name != 'nt':
        return roots
    try:
        import winreg
    except ImportError:
        return roots
    uninstall = r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
    views = [winreg.KEY_READ | winreg.KEY_WOW64_64KEY, winreg.KEY_READ | winreg.KEY_WOW64_32KEY]
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in views:
            try:
                with winreg.OpenKey(hive, uninstall, 0, view) as parent:
                    index = 0
                    while True:
                        try:
                            name = winreg.EnumKey(parent, index)
                        except OSError:
                            break
                        index += 1
                        try:
                            with winreg.OpenKey(parent, name, 0, view) as item:
                                display = str(_reg_value(item, 'DisplayName') or '')
                                folded = display.casefold()
                                if not any(word in folded for word in
                                           ('silverpalace', 'silver palace', '白银之城')):
                                    continue
                                for key in ('InstallLocation', 'DisplayIcon', 'UninstallString'):
                                    value = _reg_value(item, key)
                                    if value:
                                        roots.append(_clean_registry_path(str(value)))
                        except OSError:
                            continue
            except OSError:
                continue
    return [root for root in roots if root]


def _reg_value(key, name):
    try:
        import winreg
        value, _ = winreg.QueryValueEx(key, name)
        return value
    except OSError:
        return None


def _clean_registry_path(value: str) -> str:
    value = value.strip().strip('"')
    if ',' in value:
        value = value.split(',', 1)[0].strip('"')
    value = value.strip().strip('"')
    if os.path.isfile(value):
        return os.path.dirname(value)
    return value


def _default_install_roots() -> list[str]:
    roots = []
    for env_name in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
        base = os.environ.get(env_name)
        if not base:
            continue
        for name in ('SilverPalaceLauncherCN', 'SilverPalace', 'Silver Palace'):
            roots.append(os.path.join(base, name))
    return roots


def discover_game_exe(device_exe: str | None = None) -> str | None:
    """Find the game from config/env/running process/registry/default folders."""
    candidates = [os.environ.get('SILVER_PALACE_GAME_PATH'), device_exe]
    running = running_game_exe()
    if running:
        candidates.append(running)
    candidates.extend(_registry_install_roots())
    candidates.extend(_default_install_roots())
    for candidate in candidates:
        exe = normalize_game_exe(candidate)
        if exe:
            return exe
    return None


def _configured_game_path() -> str:
    try:
        from ok import og
        config = og.global_config.get_config(game_launch_option)
        return str(config.get(GAME_PATH_KEY) or '').strip()
    except Exception as e:
        logger.debug(f'could not read Game Path setting: {e}')
        return ''


def resolve_game_exe(device: dict | None = None) -> str:
    """Resolve the Shipping exe, preferring the explicit Game Path setting."""
    raw = _configured_game_path()
    if raw:
        exe = normalize_game_exe(raw)
        if not exe:
            raise QuickLaunchError(_GAME_PATH_INVALID.format(path=raw))
        return exe
    exe = discover_game_exe(device_exe=(device or {}).get('full_path'))
    if not exe:
        raise QuickLaunchError(_GAME_PATH_NOT_FOUND)
    return exe


def build_payload(game_dir: str, ticket: str, click_id: str, device_udid: str) -> bytes:
    obj = {
        'InstallDir': game_dir,
        'Ticket': ticket,
        'env': 'official_cn_release',
        'account': '',
        'SubPlatform': 'windows_release',
        'TrackId': '',
        'DeviceUDID': device_udid,
        'IpcPipeName': '',
        'ClickId': click_id,
        'heEpicEnv': '',
    }
    data = json.dumps(obj, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    if len(data) + 16 > _SECTION_SIZE:
        raise QuickLaunchError(f'launch payload is too large: {len(data)} bytes')
    return _encrypt(data)


def build_launch_plan(exe_path: str, now: float | None = None, new_id=None) -> LaunchPlan:
    exe_path = os.path.abspath(exe_path)
    if not os.path.isfile(exe_path):
        raise QuickLaunchError(f'游戏程序不存在：{exe_path}')
    game_dir = derive_game_dir(exe_path)
    new_id = new_id or (lambda: uuid.uuid4().hex)
    timestamp = str(int(time.time() if now is None else now))
    ticket = '|'.join((timestamp, new_id(), new_id(), new_id(), _TICKET_TAIL))
    click_id = new_id()
    device_udid = new_id()
    section_name = 'SilverPalace_' + new_id()
    payload = build_payload(game_dir, ticket, click_id, device_udid)
    key_arg = _encrypt(section_name.encode('utf-8')).decode('ascii')
    return LaunchPlan(exe_path, game_dir, section_name, payload, key_arg)


def _kernel32():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileMappingW.restype = wintypes.HANDLE
    kernel.CreateFileMappingW.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
        wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR,
    ]
    kernel.MapViewOfFile.restype = ctypes.c_void_p
    kernel.MapViewOfFile.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
        wintypes.DWORD, ctypes.c_size_t,
    ]
    kernel.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    return kernel


def create_game_section(section_name: str, payload: bytes):
    """Create and fill the launcher shared memory section; keep it alive."""
    kernel = _kernel32()
    invalid_handle = wintypes.HANDLE(-1).value
    hmap = kernel.CreateFileMappingW(
        invalid_handle, None, PAGE_READWRITE, 0, _SECTION_SIZE, section_name)
    if not hmap:
        raise QuickLaunchError(f'CreateFileMappingW 失败：{ctypes.get_last_error()}')
    view = kernel.MapViewOfFile(hmap, FILE_MAP_ALL_ACCESS, 0, 0, _SECTION_SIZE)
    if not view:
        error = ctypes.get_last_error()
        kernel.CloseHandle(hmap)
        raise QuickLaunchError(f'MapViewOfFile 失败：{error}')
    ctypes.memset(view, 0, _SECTION_SIZE)
    ctypes.memmove(view, payload, len(payload))
    return kernel, hmap, view


def close_game_section(kernel, hmap, view):
    try:
        if view:
            kernel.UnmapViewOfFile(view)
        if hmap:
            kernel.CloseHandle(hmap)
    except Exception as e:
        logger.debug(f'failed to close launch section: {e}')


class LaunchSession:
    """Own the shared memory section until the launched game process exits."""

    def __init__(self, process, kernel, hmap, view, section_name):
        self.process = process
        self.section_name = section_name
        self._kernel = kernel
        self._hmap = hmap
        self._view = view
        self._closed = False
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._wait_for_exit, name='QuickLaunchCleanup', daemon=True)

    def start_cleanup(self):
        self._thread.start()

    def _wait_for_exit(self):
        try:
            self.process.wait()
        except Exception as e:
            logger.debug(f'waiting for game process failed: {e}')
        finally:
            self.close()

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            close_game_section(self._kernel, self._hmap, self._view)
            with _sessions_lock:
                _sessions.pop(self.process.pid, None)


_sessions: dict[int, LaunchSession] = {}
_sessions_lock = threading.Lock()


def launch_game(exe_path: str, arguments: str | None = None) -> LaunchSession:
    """Start the game with a valid launch-token handshake and keep it alive."""
    plan = build_launch_plan(exe_path)
    argv = plan.argv + (shlex.split(arguments) if arguments else [])
    kernel, hmap, view = create_game_section(plan.section_name, plan.payload)
    try:
        process = subprocess.Popen(
            argv,
            cwd=os.path.dirname(plan.exe_path),
            close_fds=True,
        )
    except Exception as e:
        close_game_section(kernel, hmap, view)
        raise QuickLaunchError(f'启动游戏进程失败：{e}') from e
    session = LaunchSession(process, kernel, hmap, view, plan.section_name)
    with _sessions_lock:
        _sessions[process.pid] = session
    session.start_cleanup()
    logger.info(f'started Silver Palace without launcher: {plan.exe_path}, pid {process.pid}')
    return session


def _launch_for_device(controller, device):
    exe_path = resolve_game_exe(device)
    arguments = (controller._launch_arguments(device)
                 if hasattr(controller, '_launch_arguments') else None)
    launch_game(exe_path, arguments)


def _restore_running_game(grace: float | None = None) -> str:
    """Restore a running game, or wait for a closing process to exit.

    Returns ``'restored'`` when the existing window was brought back,
    ``'exited'`` when no game process is left (launch a fresh instance), or
    ``'running'`` when a process is still alive without a restorable window
    after ``grace`` seconds.
    """
    if restore_game_window():
        logger.info('Silver Palace is already running, restored its window')
        return 'restored'
    if grace is None:
        grace = _RUNNING_GAME_RESTORE_GRACE
    deadline = time.monotonic() + grace
    while is_game_running():
        if restore_game_window(quiet=True):
            logger.info('Silver Palace is already running, restored its window')
            return 'restored'
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            logger.info('Silver Palace is still running without a restorable window, waiting for it')
            return 'running'
        time.sleep(min(_RUNNING_GAME_RESTORE_POLL, remaining))
    logger.info('Silver Palace exited while restoring its window, launching a new instance')
    return 'exited'


def _is_taskless_controller_start(controller):
    """Whether StartController is currently running its no-task start path."""
    return (bool(getattr(controller, 'starting', False))
            and getattr(controller, '_active_task', None) is None)


def install_game_launch(controller):
    """Route the app's normal Windows start action through the quick launcher."""
    original_start_device = controller.start_device

    def start_device(initial_refresh_done=False):
        from ok import og
        manager = getattr(og, 'device_manager', None)
        device = manager.get_preferred_device() if manager else None
        uses_child_session = getattr(manager, 'uses_child_session', lambda: False)()
        if not device or device.get('device') != 'windows' or uses_child_session:
            return original_start_device(initial_refresh_done=initial_refresh_done)
        taskless_start = _is_taskless_controller_start(controller)
        if device.get('connected'):
            # Resuming the executor or opening the app must not pull the game
            # forward. Only an explicitly requested task may change focus.
            if not taskless_start and is_game_running():
                restore_game_window()
            return original_start_device(initial_refresh_done=initial_refresh_done)
        try:
            # The top-right run switch calls start() without a task. When the
            # game is not connected, pressing that switch is an explicit request
            # to launch it; do not skip the quick launcher just because no
            # one-time task was selected.
            if is_game_running():
                # The game can lose its window handle when minimized; never start
                # a duplicate while it lives.  If the old process is shutting down
                # and exits while we wait, launch a fresh instance afterwards.
                if _restore_running_game() == 'exited':
                    _launch_for_device(controller, device)
            else:
                _launch_for_device(controller, device)
        except QuickLaunchError as e:
            logger.error(f'quick launch failed: {e}')
            communicate.starting_emulator.emit(True, str(e), 0)
            return False
        except Exception as e:
            logger.error(f'quick launch unexpected error: {e}', e)
            communicate.starting_emulator.emit(True, f'启动游戏失败：{e}', 0)
            return False
        if not controller._wait_until_started_window_stable():
            return False
        if not controller._wait_until_device_ready():
            return False
        controller.resize_to_requested_size()
        communicate.starting_emulator.emit(True, None, 0)
        return True

    controller.start_device = start_device
    return start_device
