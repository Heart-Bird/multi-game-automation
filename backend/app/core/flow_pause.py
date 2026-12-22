"""Pause requests for a single flow run, shared by the server and session workers."""

import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="ascii")
    except FileNotFoundError:
        return ""


def _write(path: Path, value: str) -> None:
    file = NamedTemporaryFile("w", encoding="ascii", dir=path.parent, delete=False)
    temporary = Path(file.name)
    try:
        with file:
            file.write(value)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class FlowPause:
    def __init__(self, run_dir: Path):
        self.request = run_dir / "run.pause"
        self.acknowledgement = run_dir / "run.paused"
        self.finalizing = run_dir / "run.finalizing"

    @property
    def requested(self) -> bool:
        return self.request.is_file()

    def set_requested(self, paused: bool) -> None:
        if paused:
            if not self.requested:
                _write(self.request, uuid4().hex)
        else:
            self.request.unlink(missing_ok=True)

    def state(self) -> str:
        token = _read(self.request)
        if not token:
            return "running"
        return "paused" if _read(self.acknowledgement) == token else "pausing"

    def wait(self, stopping) -> float:
        token = _read(self.request)
        if not token or stopping():
            return 0.0
        started = time.monotonic()
        acknowledged = ""
        try:
            while token and not stopping():
                if token != acknowledged:
                    _write(self.acknowledgement, token)
                    acknowledged = token
                time.sleep(0.1)
                token = _read(self.request)
        finally:
            self.acknowledgement.unlink(missing_ok=True)
        return time.monotonic() - started


class StepTimeout:
    """Charge elapsed time while a step is running or preparing to pause."""

    def __init__(self, seconds: int | None, run_dir: Path):
        self.remaining = seconds
        self.control = FlowPause(run_dir)
        self.checked = time.monotonic()
        self.was_paused = False

    def expired(self) -> bool:
        if self.remaining is None:
            return False
        now = time.monotonic()
        paused = self.control.state() == "paused"
        if not paused and not self.was_paused:
            self.remaining -= now - self.checked
        self.checked = now
        self.was_paused = paused
        return self.remaining <= 0 and not paused
