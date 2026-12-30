"""Run ANY native OK-AP task headlessly with optional per-node config overrides."""

import json
import re
import sys
import traceback
from pathlib import Path
from threading import Event, Thread


def ap_onetime_tasks(config, task_name=None):
    tasks = list(config["onetime_tasks"])
    if task_name == "ApReadyTask":
        tasks.append(["__main__", "ApReadyTask"])
    elif task_name in (None, "HomeMillTask") and not any(name == "HomeMillTask" for _, name, *_ in tasks):
        tasks.append(["ap_mill_task", "HomeMillTask"])
    return tasks


def run_home_harvest(task, add_seeds=False):
    deposit = getattr(task, "_add_seeds", None)
    if add_seeds and not callable(deposit):
        raise RuntimeError("当前 OK-AP 版本不支持自动添加种子。")

    claim = getattr(task, "claim", None)
    if callable(claim):
        result = claim()
    else:
        from src.home.harvest import claim_home

        result = claim_home(task)
    if result is False or not add_seeds:
        return result
    return deposit()


def install_backpack_close_delay():
    """Give the backpack transition time to finish before retrying Esc."""
    from src.home import inventory

    def close_backpack(reader):
        task = reader.task
        for frame in task.loop(5, raise_if_time_out=False):
            if frame is None:
                continue
            if task._ui_page_appear_in_frame(inventory.page_menu, frame):
                return
            image = inventory.reference_frame(frame)
            if inventory.active_tab(image) is not None or inventory.active_equip_tab(image) is not None:
                task.send_key("esc", after_sleep=2.0)
        raise inventory.HomeReadError("Could not close backpack")

    inventory.HomeInventory._close_backpack = close_backpack


def main():
    from nte_session import process_session_id, require_run_session

    session = require_run_session()
    args = list(sys.argv[1:])

    loop_mill = None
    call_claim = False
    override_path = None

    filtered = []
    i = 0
    while i < len(args):
        if args[i] == "--loop-mill":
            loop_mill = True
            i += 1
        elif args[i] == "--single-mill":
            loop_mill = False
            i += 1
        elif args[i] == "--call-claim":
            call_claim = True
            i += 1
        elif args[i] == "--config-override" and i + 1 < len(args):
            override_path = Path(args[i + 1])
            i += 2
        else:
            filtered.append(args[i])
            i += 1

    name, image, pid, result, stop = filtered[:5]
    image, pid = Path(image), int(pid)
    result, stop = Path(result), Path(stop)

    overrides = {}
    if override_path and override_path.is_file():
        overrides = json.loads(override_path.read_text(encoding="utf-8-sig"))

    sys.argv = [str(Path.cwd() / "main.py"), "--headless", "--resize", "1920x1080"]
    sys.path.insert(0, str(Path.cwd()))
    import psutil
    import win32process
    from ok import OK, TaskDisabledException, WaitFailedException
    from src.config import config
    from src.core.base_game_task import BaseGameTask
    from src.interaction.mouse import InputFocusError

    from ap_restock_policy import install_for_platform

    install_for_platform()
    if name in ("HomeInventoryTask", "HomeOrderTask"):
        from ap_home_production import install_parallel_production

        install_parallel_production()
    if name != "ApReadyTask":
        install_backpack_close_delay()

    game = psutil.Process(pid)

    def check_game(hwnd=None):
        if (
            not game.is_running()
            or process_session_id(pid) != session
            or Path(game.exe()) != image
            or (hwnd is not None and (not hwnd or win32process.GetWindowThreadProcessId(hwnd)[1] != pid))
        ):
            raise RuntimeError("未能确认捕获的是本次 Flow 的分身游戏窗口。")

    class ApReadyTask(BaseGameTask):
        def run(self):
            self.check_resolution()
            for _ in self.loop(240, yield_frame=False, raise_if_time_out=False):
                try:
                    if not self.click_start_journey() and self._ensure_main(esc=False, time_out=6):
                        return
                except (InputFocusError, WaitFailedException):
                    pass
                self.sleep(0.8)
            raise RuntimeError("等待蓝色星原进入大世界超时，请检查分身中的登录界面。")

        def handle_login(self, *frames):
            return super().handle_login(*frames) or self.click_start_journey(frames[0] if frames else None)

        def click_start_journey(self, frame=None):
            button = self.ocr(
                match=re.compile(r"^(?:开始旅程|開始旅程|开启旅程|開啟旅程)$"),
                box=self.box_of_screen(0.34, 0.78, 0.66, 0.93),
                frame=frame,
            )
            if not button:
                return False
            self.click(button[0], after_sleep=1)
            return True

    globals()["ApReadyTask"] = ApReadyTask

    def no_launch(_):
        return None

    check_game()
    settings = dict(config)
    settings.pop("gui", None)
    settings.pop("child_session", None)
    settings.update(use_gui=False, custom_tasks=False, plugin=False, trigger_tasks=[])
    settings["screenshots_folder"] = str(result.with_suffix(".screenshots"))
    settings["windows"] = dict(config["windows"], exe=[image.name], calculate_pc_exe_path=no_launch)
    settings["onetime_tasks"] = ap_onetime_tasks(config, name)
    runtime = OK(settings)
    done = Event()
    status = {}

    def watch():
        while not done.wait(0.25):
            if stop.is_file():
                runtime.exit_event.set()
                return

    try:
        task, _ = runtime.get_task(name)
        from flow_pause_hooks import install_ok_pause

        install_ok_pause(task.executor, stop)
        if name == "HomeOrderTask" and hasattr(task, "_read_catalog"):
            from ap_home_orders import install_home_order_fixes
            install_home_order_fixes(task)
        native_run = task.run
        if call_claim:
            from functools import partial

            native_run = partial(run_home_harvest, task, overrides.get("自动添加种子") is True)
        ensure_before_run = task.should_ensure_main_on_start
        task.should_ensure_main_on_start = lambda: False

        # Merge tool saved config with per-node overrides
        task.config = dict(task.config)
        task.config.update(overrides)
        task.config["Exit After Task"] = False
        if name == "HomeMillTask" and loop_mill is not None:
            task.config.update({"先执行家园每日收菜": False, "循环执行": loop_mill})

        def record_run():
            try:
                check_game(task.get_game_hwnd())
                if name != "ApReadyTask" and ensure_before_run():
                    task.ensure_main()
                check_game(task.get_game_hwnd())
                returned = native_run()
                error = task.info_get("Error")
                if returned is False or error:
                    status.update(status="failed", detail=str(error or "OK-AP 报告任务失败。"))
                else:
                    detail = "已进入大世界。" if name == "ApReadyTask" else "OK-AP 任务正常结束，处理明细见日志。"
                    status.update(status="completed", detail=detail)
            except TaskDisabledException:
                stopped = stop.is_file()
                status.update(
                    status="cancelled" if stopped else "failed",
                    detail="已停止任务。" if stopped else "OK-AP 中止了任务。",
                )
                raise
            except Exception as error:
                status.update(status="failed", detail=str(error) or type(error).__name__)
                raise

        task.run = record_run
        tracker = Thread(target=watch, daemon=True)
        tracker.start()
        runtime.run_task(task, exit_after=False)
    except Exception as error:
        traceback.print_exc()
        if not status:
            status.update(status="failed", detail=str(error) or type(error).__name__)
    finally:
        done.set()
        runtime.quit()

    if not status:
        status.update(status="failed", detail="OK-AP 未进入任务执行阶段。")
    temporary = result.with_suffix(".tmp")
    temporary.write_text(json.dumps(status, ensure_ascii=False), encoding="utf-8")
    temporary.replace(result)


if __name__ == "__main__":
    main()
