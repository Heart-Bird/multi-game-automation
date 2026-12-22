"""Cooperative pause checkpoints in the bundled game automation runtimes."""

import os
from pathlib import Path
import sys


def get_control():
    run_dir = os.environ.get("MGA_FLOW_RUN_DIR")
    if not run_dir:
        return None
    backend = str(Path(__file__).resolve().parents[1] / "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)
    from app.core.flow_pause import FlowPause

    return FlowPause(Path(run_dir))


def install_ok_pause(executor, stop_flag):
    control = get_control()
    if control is None:
        return
    native_blocked = executor.blocked_by_pause

    def blocked_by_pause():
        if control.requested and executor.is_executor_thread():
            interaction = executor.interaction
            if not (getattr(interaction, "_operating", False) or getattr(interaction, "has_held_inputs", False)):
                paused_for = control.wait(lambda: stop_flag.is_file() or executor.exit_event.is_set())
                if stop_flag.is_file():
                    executor.exit_event.set()
                if paused_for:
                    executor.pause_end_time += paused_for
                    executor.reset_scene(check_enabled=False)
        return native_blocked()

    executor.blocked_by_pause = blocked_by_pause


def run_petit_agent():
    from maapetit.agent.main import main
    from maapetit.agent.task_control import ForegroundSession

    control = get_control()
    native_wait = ForegroundSession.wait
    stop_flag = Path(os.environ["MAA_STOP_FLAG"])

    def wait(session, *args, **kwargs):
        if control and control.requested and session.started and not stop_flag.is_file() and not session.stopped():
            if session._required_generation is None and session.begin_pause() is not None:
                try:
                    session.release_inputs()
                    control.wait(lambda: stop_flag.is_file() or session.stopped())
                finally:
                    session.end_pause()
        return native_wait(session, *args, **kwargs)

    ForegroundSession.wait = wait
    main()


if __name__ == "__main__":
    run_petit_agent()
