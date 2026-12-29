"""Failure-triggered DSH repair sessions for unattended Flow runs.

The hook is deliberately narrow: only scheduled failures of configured Flow
ids are eligible.  A failure writes an immutable incident folder, one DSH
headless session is asked to diagnose/fix it, and only an explicit, validated
repair decision can start one retry.  A failed retry never starts another DSH
session (the next scheduled run is a separate incident).
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from app.core.paths import AUTO_REPAIR_DIR, PROJECT_ROOT


logger = logging.getLogger(__name__)

RETRY_TRIGGER_PREFIX = "auto-repair:"
_REPAIR_SCHEMA_VERSION = 1
_INCIDENT_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_REPAIR_PATH_PREFIXES = ("scripts/", "docs/", "backend/tests/")
_REPAIR_PATH_FILES = {"AGENTS.md"}


DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    # First version is intentionally limited to the one Flow the user asked
    # for.  Add other ids here only after this Flow has been validated in use.
    "flow_ids": ["sp-daily"],
    "scheduled_only": True,
    "daily_limit": 2,
    "dsh_profile": "sp-repair",
    "dsh_patch": "scripts/dsh_repair_profile.yml",
    "dsh_executable": "",
    "dsh_install_dir": "",
    "dsh_home": "",
    "timeout_seconds": 1800,
    # This host's Windows ACL sandbox cannot grant workspace-write (Win32
    # error 5), so the dedicated headless profile uses the same full-access
    # preset as the main DSH session.  The prompt and the outer changed-path
    # allowlist are guardrails here, not an OS security boundary.
    "permission_mode": "danger-full-access",
}


class AutoRepairError(RuntimeError):
    """A bounded, recordable problem in the repair pipeline."""


def _local_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _local_date() -> str:
    return datetime.now().astimezone().date().isoformat()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    temp.write_text(
        json.dumps(value, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temp, path)


def parse_dsh_jsonl(text: str) -> dict[str, Any]:
    """Read only the fields of the documented ``--json`` stream we rely on."""
    session_id: str | None = None
    final: dict[str, Any] | None = None
    error_event: dict[str, Any] | None = None
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "session" and not session_id:
            session_id = event.get("sessionId")
        elif kind == "final":
            final = event
        elif kind == "error" and error_event is None:
            error_event = event
    reason = final.get("reason") if isinstance(final, dict) else None
    reason_kind = reason.get("kind") if isinstance(reason, dict) else None
    return {
        "session_id": session_id,
        "final_reason": reason_kind,
        "final_text": (final or {}).get("text") if isinstance(final, dict) else None,
        "error_event": error_event,
    }


def validate_decision(decision: Any) -> str | None:
    """Return a rejection reason, or ``None`` for a well-formed decision."""
    if not isinstance(decision, dict):
        return "repair-decision.json 不是合法的 JSON 对象"
    status = decision.get("status")
    if status not in ("fixed", "not_fixed", "needs_user"):
        return "decision.status 必须是 fixed / not_fixed / needs_user"
    if not isinstance(decision.get("summary"), str) or not decision["summary"].strip():
        return "decision.summary 缺失"
    if not isinstance(decision.get("retry_recommended"), bool):
        return "decision.retry_recommended 必须是布尔值"
    checks = decision.get("checks")
    if checks is not None and not isinstance(checks, list):
        return "decision.checks 必须是数组"
    if status == "fixed":
        changed = decision.get("changed_files")
        if not isinstance(changed, list) or not any(
            isinstance(item, str) and item.strip() for item in changed
        ):
            return "decision.status=fixed 但没有列出 changed_files"
        if not isinstance(checks, list) or not checks:
            return "decision.status=fixed 但没有 checks"
        if not any(
            isinstance(item, dict) and item.get("exit_code") == 0
            for item in checks
        ):
            return "decision.status=fixed 但没有 exit_code=0 的检查"
    return None


def is_allowed_repair_path(relative_path: str) -> bool:
    """Whether the automatic repair session may change this repository path."""
    normalized = Path(os.path.normpath(relative_path)).as_posix()
    if normalized.startswith("../") or normalized == ".." or normalized.startswith("/"):
        return False
    return normalized in _REPAIR_PATH_FILES or normalized.startswith(_REPAIR_PATH_PREFIXES)


class AutoRepairService:
    """Serialize failure incidents and one bounded DSH repair per incident."""

    def __init__(
        self,
        *,
        base_dir: Path | None = None,
        project_root: Path | None = None,
        config_override: dict[str, Any] | None = None,
        dsh_runner: Callable[[str, str, dict[str, Any], Path], dict[str, Any]] | None = None,
        retry_runner: Callable[[str, str, str], dict[str, Any]] | None = None,
        synchronously: bool = False,
    ) -> None:
        self.base_dir = Path(base_dir) if base_dir else AUTO_REPAIR_DIR
        self.incidents_dir = self.base_dir / "incidents"
        self.config_path = self.base_dir / "config.json"
        self.project_root = Path(project_root) if project_root else PROJECT_ROOT
        self._config_override = dict(config_override) if config_override is not None else None
        self._dsh_runner = dsh_runner
        self._retry_runner = retry_runner
        self._synchronously = synchronously
        self._lock = threading.RLock()
        self._threads: dict[str, threading.Thread] = {}
        self._ensured = False
        self._recovered = False

    # ------------------------------------------------------------------ config
    def _ensure_layout(self) -> None:
        if self._ensured:
            return
        with self._lock:
            self.incidents_dir.mkdir(parents=True, exist_ok=True)
            if self._config_override is None and not self.config_path.exists():
                defaults = dict(DEFAULT_CONFIG)
                defaults["dsh_executable"] = os.environ.get("DSH_NODE_EXECUTABLE", "")
                defaults["dsh_install_dir"] = os.environ.get("DSH_INSTALL_DIR", "")
                defaults["dsh_home"] = os.environ.get("DSH_HOME", "")
                _write_json(self.config_path, defaults)
            self._ensured = True

    def load_config(self) -> dict[str, Any]:
        config = dict(DEFAULT_CONFIG)
        if self._config_override is not None:
            config.update(self._config_override)
            return config
        self._ensure_layout()
        saved = _read_json(self.config_path)
        if isinstance(saved, dict):
            config.update(saved)
        return config

    def start(self) -> None:
        """Create the incident folder and recover queued incidents at startup."""
        self._ensure_layout()
        if self._recovered:
            return
        self._recovered = True
        self.recover_pending()

    def recover_pending(self) -> list[str]:
        """Restart queued incidents; never blindly resume an interrupted run."""
        self._ensure_layout()
        started: list[str] = []
        for directory in sorted(self.incidents_dir.glob("*")):
            state = _read_json(directory / "state.json")
            if not isinstance(state, dict):
                continue
            incident_id = str(state.get("incident_id") or directory.name)
            stage = state.get("stage")
            if stage == "queued":
                self._spawn(incident_id)
                started.append(incident_id)
            elif stage in ("repairing", "starting_retry"):
                self._update_state(
                    incident_id,
                    stage="repair_interrupted",
                    outcome="escalated",
                    last_error="后端在自动修复完成前退出；不自动重复调用或重跑。",
                )
        return started

    # ---------------------------------------------------------------- records
    def _incident_dir(self, incident_id: str) -> Path:
        if not _INCIDENT_ID_RE.fullmatch(incident_id):
            raise AutoRepairError(f"非法 incident_id: {incident_id!r}")
        return self.incidents_dir / incident_id

    def _read_state(self, incident_id: str) -> dict[str, Any] | None:
        state = _read_json(self._incident_dir(incident_id) / "state.json")
        return state if isinstance(state, dict) else None

    def _update_state(self, incident_id: str, **changes: Any) -> dict[str, Any]:
        with self._lock:
            path = self._incident_dir(incident_id) / "state.json"
            state = _read_json(path)
            if not isinstance(state, dict):
                state = {"incident_id": incident_id}
            state.update(changes)
            state["updated_at"] = _local_now()
            _write_json(path, state)
            return state

    def _today_attempts(self) -> int:
        today = _local_date()
        count = 0
        for directory in self.incidents_dir.glob("*"):
            state = _read_json(directory / "state.json")
            if (isinstance(state, dict) and state.get("attempted")
                    and state.get("attempt_date") == today):
                count += 1
        return count

    def _snapshot_failure(self, run: dict[str, Any], incident_id: str) -> dict[str, Any]:
        steps: list[dict[str, Any]] = []
        run_dir = Path(run.get("log_dir") or "")
        for step in run.get("steps") or []:
            if not isinstance(step, dict):
                continue
            log_name = step.get("log_file")
            log_path = (run_dir / str(log_name)).resolve() if log_name and run_dir else None
            steps.append({
                "index": step.get("index"),
                "task": step.get("task"),
                "title": step.get("title"),
                "phase": step.get("phase"),
                "status": step.get("status"),
                "attempts": step.get("attempts"),
                "started_at": step.get("started_at"),
                "finished_at": step.get("finished_at"),
                "log_path": str(log_path) if log_path and log_path.exists() else None,
                "detail_excerpt": str(step.get("detail") or "")[:6000],
            })
        screenshot: str | None = None
        source_shot = Path(tempfile.gettempdir()) / "mga_sp_training_failure.png"
        if source_shot.is_file():
            target = self._incident_dir(incident_id) / "failure.png"
            try:
                shutil.copy2(source_shot, target)
                screenshot = str(target)
            except OSError:
                screenshot = None
        return {
            "schema_version": _REPAIR_SCHEMA_VERSION,
            "incident_id": incident_id,
            "run_id": run.get("id"),
            "flow_id": run.get("flow_id"),
            "flow_name": run.get("flow_name"),
            "trigger": run.get("trigger"),
            "status": run.get("status"),
            "error": run.get("error"),
            "started_at": run.get("started_at"),
            "finished_at": run.get("finished_at"),
            "run_dir": str(run_dir) if run_dir else str(run.get("log_dir") or ""),
            "after_action": (run.get("plan") or {}).get("after_action") or "keep",
            "target": run.get("target") or "twin",
            "steps": steps,
            "failure_screenshot": screenshot,
            "created_at": _local_now(),
        }

    # --------------------------------------------------------------- lifecycle
    def on_run_finished(self, run: dict[str, Any] | None) -> bool:
        """Hook called for every terminal Flow run.  Returns whether a repair was queued."""
        if not isinstance(run, dict):
            return False
        trigger = str(run.get("trigger") or "")
        status = str(run.get("status") or "")
        if trigger.startswith(RETRY_TRIGGER_PREFIX):
            incident_id = trigger[len(RETRY_TRIGGER_PREFIX):]
            self._record_retry_result(incident_id, status, run)
            return False
        if status != "failed":
            return False

        config = self.load_config()
        if not config.get("enabled"):
            return False
        if str(run.get("flow_id") or "") not in (config.get("flow_ids") or []):
            return False
        if config.get("scheduled_only", True) and not trigger.startswith("schedule:"):
            return False

        incident_id = str(run.get("id") or "")
        if not _INCIDENT_ID_RE.fullmatch(incident_id):
            return False
        directory = self._incident_dir(incident_id)
        with self._lock:
            if directory.exists():
                return False
            directory.mkdir(parents=True, exist_ok=True)
            incident = self._snapshot_failure(run, incident_id)
            _write_json(directory / "incident.json", incident)
            limit = max(0, int(config.get("daily_limit", 0) or 0))
            if self._today_attempts() >= limit:
                _write_json(directory / "state.json", {
                    "schema_version": _REPAIR_SCHEMA_VERSION,
                    "incident_id": incident_id,
                    "run_id": incident_id,
                    "stage": "blocked_daily_limit",
                    "outcome": "manual",
                    "attempted": False,
                    "attempt_date": _local_date(),
                    "created_at": _local_now(),
                    "updated_at": _local_now(),
                    "last_error": f"今日自动修复次数已达上限 {limit}",
                })
                return False
            _write_json(directory / "state.json", {
                "schema_version": _REPAIR_SCHEMA_VERSION,
                "incident_id": incident_id,
                "run_id": incident_id,
                "stage": "queued",
                "attempted": True,
                "attempt_date": _local_date(),
                "created_at": _local_now(),
                "updated_at": _local_now(),
            })
        self._spawn(incident_id)
        return True

    def _spawn(self, incident_id: str) -> None:
        if self._synchronously:
            self._repair_worker(incident_id)
            return
        with self._lock:
            existing = self._threads.get(incident_id)
            if existing is not None and existing.is_alive():
                return
            thread = threading.Thread(
                target=self._repair_worker,
                args=(incident_id,),
                name=f"dsh-repair-{incident_id}",
                daemon=True,
            )
            self._threads[incident_id] = thread
        thread.start()

    def _record_retry_result(self, incident_id: str, status: str, run: dict[str, Any]) -> None:
        stage, outcome = {
            "completed": ("resolved", "resolved"),
            "failed": ("retry_failed", "escalated"),
            "cancelled": ("retry_cancelled", "manual"),
        }.get(status, ("retry_finished", "manual"))
        self._update_state(
            incident_id,
            stage=stage,
            outcome=outcome,
            retry_run_id=run.get("id"),
            retry_finished_at=_local_now(),
            retry_status=status,
        )

    # ----------------------------------------------------------- repair worker
    def _repair_worker(self, incident_id: str) -> None:
        directory = self._incident_dir(incident_id)
        try:
            incident = _read_json(directory / "incident.json")
            if not isinstance(incident, dict):
                raise AutoRepairError("incident.json 无法读取")
            config = self.load_config()
            state = self._read_state(incident_id) or {}
            if state.get("stage") != "queued":
                return
            head_before = self._git(["rev-parse", "HEAD"])
            prompt = self._build_prompt(incident, directory)
            (directory / "prompt.txt").write_text(prompt, encoding="utf-8")
            self._update_state(
                incident_id,
                stage="repairing",
                repair_started_at=_local_now(),
                base_head=head_before,
            )
            result = self._run_dsh(directory, prompt, config, incident)
            self._update_state(
                incident_id,
                repair_finished_at=_local_now(),
                dsh_exit_code=result.get("returncode"),
                dsh_session_id=result.get("session_id"),
                dsh_duration_seconds=result.get("duration_seconds"),
                dsh_timed_out=bool(result.get("timed_out")),
            )
            gate_reason = self._repair_gate(result, directory)
            if gate_reason is not None:
                self._update_state(
                    incident_id,
                    stage="repair_not_authorized",
                    outcome="escalated",
                    last_error=gate_reason,
                )
                return

            ok, gate_reason, changed = self._validate_workspace(head_before)
            self._update_state(incident_id, changed_files=changed)
            if not ok:
                self._update_state(
                    incident_id,
                    stage="repair_validation_failed",
                    outcome="escalated",
                    last_error=gate_reason,
                )
                return

            decision = _read_json(directory / "repair-decision.json") or {}
            self._update_state(
                incident_id,
                stage="starting_retry",
                outcome="retrying",
                decision=decision,
            )
            retry_run = self._start_retry(incident, config)
            self._update_state(
                incident_id,
                stage="retry_started",
                retry_run_id=retry_run.get("id"),
                retry_started_at=_local_now(),
            )
        except Exception as exc:  # never let a hook thread fail the caller
            try:
                self._update_state(
                    incident_id,
                    stage="repair_error",
                    outcome="escalated",
                    last_error=f"{type(exc).__name__}: {exc}",
                )
            except Exception:
                logger.exception("Unable to record DSH repair failure for %s", incident_id)

    def _repair_gate(self, result: dict[str, Any], directory: Path) -> str | None:
        if result.get("timed_out"):
            return "DSH 修复会话超时"
        if result.get("returncode") != 0:
            return f"DSH 退出码为 {result.get('returncode')}"
        if result.get("final_reason") != "completed":
            return f"DSH final 结束原因不是 completed：{result.get('final_reason')!r}"
        decision = _read_json(directory / "repair-decision.json")
        reason = validate_decision(decision)
        if reason is not None:
            return reason
        if decision.get("status") != "fixed":
            return f"修复会话判定为 {decision.get('status')}"
        if decision.get("retry_recommended") is not True:
            return "修复会话没有建议自动重跑"
        return None

    def _validate_workspace(self, head_before: str) -> tuple[bool, str, list[str]]:
        try:
            check = subprocess.run(
                # Windows working trees may legitimately use CRLF.  Treat a
                # trailing CR as line-ending state, not trailing whitespace;
                # otherwise a correct one-line edit is rejected despite its
                # own repo tests passing.
                ["git", "-c", "core.whitespace=cr-at-eol", "diff", "--check", head_before],
                cwd=self.project_root, capture_output=True, timeout=30,
            )
            if check.returncode != 0:
                text = (check.stdout + check.stderr).decode("utf-8", "replace")[:1500]
                return False, f"git diff --check 未通过：{text}", []
            changed_text = self._git(["diff", "--name-only", head_before])
            untracked_text = self._git(["ls-files", "--others", "--exclude-standard"])
            changed = sorted(set(
                [line.strip() for line in changed_text.splitlines() if line.strip()]
                + [line.strip() for line in untracked_text.splitlines() if line.strip()]
            ))
            if not changed:
                return False, "decision 声称已修复，但工作区没有实际代码改动", []
            for rel in changed:
                path = (self.project_root / rel).resolve()
                if not path.is_relative_to(self.project_root):
                    return False, f"改动路径越界：{rel}", changed
                normalized = path.relative_to(self.project_root).as_posix()
                if not is_allowed_repair_path(normalized):
                    return (
                        False,
                        "自动修复只允许改 worker 脚本、文档和测试（scripts/、docs/、"
                        f"backend/tests/、AGENTS.md）；越界文件：{normalized}",
                        changed,
                    )
                if path.suffix.lower() == ".py":
                    compiled = subprocess.run(
                        [sys.executable, "-m", "py_compile", str(path)],
                        cwd=self.project_root, capture_output=True, timeout=60,
                    )
                    if compiled.returncode != 0:
                        err = (compiled.stderr or compiled.stdout).decode("utf-8", "replace")[:1500]
                        return False, f"改动过的 Python 文件无法编译：{rel}: {err}", changed
            return True, "", changed
        except Exception as exc:
            return False, f"外层工作区校验失败：{type(exc).__name__}: {exc}", []

    def _git(self, args: list[str]) -> str:
        completed = subprocess.run(
            ["git", *args],
            cwd=self.project_root,
            capture_output=True,
            timeout=30,
        )
        if completed.returncode != 0:
            message = (completed.stderr or completed.stdout).decode("utf-8", "replace")[:1200]
            raise AutoRepairError(f"git {' '.join(args)} 失败：{message}")
        return completed.stdout.decode("utf-8", "replace").strip()

    def _start_retry(self, incident: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        incident_id = str(incident["incident_id"])
        if self._retry_runner is not None:
            return self._retry_runner(
                str(incident["flow_id"]),
                f"{RETRY_TRIGGER_PREFIX}{incident_id}",
                str(incident.get("after_action") or "keep"),
            )
        # Imported lazily so importing the hook service (or running its tests)
        # does not construct/import the whole backend service graph twice.
        from app.services.run_service import run_service

        return run_service.start_flow_run(
            flow_id=str(incident["flow_id"]),
            trigger=f"{RETRY_TRIGGER_PREFIX}{incident_id}",
            after_action=str(incident.get("after_action") or "keep"),
        )

    # --------------------------------------------------------------- DSH call
    def _resolve_dsh(self, config: dict[str, Any]) -> tuple[str, Path, Path]:
        executable = str(
            config.get("dsh_executable")
            or os.environ.get("DSH_NODE_EXECUTABLE")
            or ""
        ).strip()
        install_dir = str(
            config.get("dsh_install_dir")
            or os.environ.get("DSH_INSTALL_DIR")
            or ""
        ).strip()
        if not executable or not Path(executable).is_file():
            raise AutoRepairError("没有可用的 DSH_NODE_EXECUTABLE / dsh_executable 配置")
        # ``DSH_INSTALL_DIR`` lives inside app.asar.  Electron-as-Node reads
        # that archive virtually, while this normal Python process cannot
        # Path.exists() it; validate only the ordinary filesystem portions.
        if not install_dir:
            raise AutoRepairError("没有可用的 DSH_INSTALL_DIR / dsh_install_dir 配置")
        bin_js = Path(install_dir) / "lib" / "bin.js"
        patch_value = str(config.get("dsh_patch") or "").strip()
        patch_path = Path(patch_value)
        if not patch_path.is_absolute():
            patch_path = self.project_root / patch_path
        if not patch_path.is_file():
            raise AutoRepairError(f"DSH 修复 profile overlay 不存在：{patch_path}")
        return executable, bin_js, patch_path

    def _run_dsh(
        self,
        directory: Path,
        prompt: str,
        config: dict[str, Any],
        incident: dict[str, Any],
    ) -> dict[str, Any]:
        if self._dsh_runner is not None:
            return self._dsh_runner(str(directory), prompt, config, directory)
        executable, bin_js, patch_path = self._resolve_dsh(config)
        command = [
            executable,
            str(bin_js),
            "--profile", str(config.get("dsh_profile") or "sp-repair"),
            "--patch", str(patch_path),
            "--json",
            "--permission-mode", str(config.get("permission_mode") or "danger-full-access"),
            "--approval-policy", "never",
            "-",
        ]
        env = os.environ.copy()
        env["ELECTRON_RUN_AS_NODE"] = "1"
        dsh_home = str(config.get("dsh_home") or os.environ.get("DSH_HOME") or "").strip()
        if dsh_home:
            env["DSH_HOME"] = dsh_home
        profile = str(config.get("dsh_profile") or "sp-repair")
        home_dir = Path(dsh_home) if dsh_home else Path.home() / ".dsh"
        if not (home_dir / "profiles" / profile).is_dir():
            bootstrap = subprocess.run(
                [executable, str(bin_js), "--profile", profile,
                 "--from-default-profile", "headless", "--help"],
                cwd=self.project_root, env=env, capture_output=True, timeout=120,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if bootstrap.returncode != 0 or not (home_dir / "profiles" / profile).is_dir():
                detail = (bootstrap.stderr or bootstrap.stdout).decode("utf-8", "replace")[:1000]
                raise AutoRepairError(f"无法初始化 DSH {profile} profile：{detail}")
        stdout_path = directory / "dsh.stdout.jsonl"
        stderr_path = directory / "dsh.stderr.log"
        timed_out = False
        returncode: int | None = None
        started = time.monotonic()
        try:
            with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
                completed = subprocess.run(
                    command,
                    input=prompt.encode("utf-8"),
                    stdout=stdout,
                    stderr=stderr,
                    cwd=self.project_root,
                    env=env,
                    timeout=max(1, int(config.get("timeout_seconds") or 1800)),
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                returncode = completed.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
        duration = round(time.monotonic() - started, 1)
        text = stdout_path.read_text(encoding="utf-8", errors="replace") if stdout_path.exists() else ""
        parsed = parse_dsh_jsonl(text)
        return {
            **parsed,
            "returncode": returncode,
            "timed_out": timed_out,
            "duration_seconds": duration,
        }

    # --------------------------------------------------------------- prompt
    def _build_prompt(self, incident: dict[str, Any], directory: Path) -> str:
        decision_path = directory / "repair-decision.json"
        incident_path = directory / "incident.json"
        run_dir = incident.get("run_dir") or ""
        lines = [
            "# 自动修复任务",
            "",
            "你是多游戏自动化平台的故障修复会话。平台的一次**定时**流程失败了；"
            "请先读故障单、代码和日志，定位根因，做最小修复，验证后写入决策文件。"
            "本会话只能读日志/查看截图/编辑仓库/离线测试，**不要操作游戏**。",
            "",
            "## 输入",
            f"- 故障单：`{incident_path}`",
            f"- 运行目录：`{run_dir}`",
            f"- incident_id：`{incident.get('incident_id')}`",
            f"- run_id：`{incident.get('run_id')}`",
            f"- flow_id：`{incident.get('flow_id')}`",
            f"- 触发方式：`{incident.get('trigger')}`",
            f"- 失败状态：`{incident.get('status')}`",
            f"- 任务级 error：`{incident.get('error')!r}`",
            "- 失败步骤摘要：",
        ]
        for step in incident.get("steps") or []:
            if step.get("status") not in ("completed", "skipped", "cancelled"):
                lines.append(
                    f"  - {step.get('task')} [{step.get('status')}] "
                    f"log={step.get('log_path')}\n"
                    f"    {str(step.get('detail_excerpt') or '')[:2000]}"
                )
        if incident.get("failure_screenshot"):
            lines.append(f"- 失败时截图（必要时查看）：`{incident['failure_screenshot']}`")
        vision_files = []
        if run_dir:
            try:
                vision_files = sorted(
                    str(path) for path in Path(run_dir).glob("*.vision.json")
                )
            except OSError:
                vision_files = []
        if vision_files:
            lines.append(
                "- 本次运行的本地视觉兜底诊断（只读辅助，不替代日志、代码或回执）："
                + "、".join(f"`{path}`" for path in vision_files)
            )
            lines.append(
                "  对应 `*.vision.png` 可能含 UID/账号信息，只可在本地查看、不要复制进仓库；"
                "模型给出的结论和坐标可能有误，不能据此自动点击或判定领奖/扣体力成功。"
            )
        lines += [
            "",
            "## 工作边界",
            f"- 仓库根目录：`{self.project_root}`。先读 `AGENTS.md` 与相关的 `docs/silver-palace/README.md` 条目。",
            "- 本机 Windows ACL 沙箱无法授权 workspace-write，所以本会话用全权限预设启动；这不是扩大任务范围。严格只改允许范围内的文件。",
            "- 自动修复只允许改 `scripts/`、`docs/`、`backend/tests/` 和 `AGENTS.md`。`backend/app/`、`flows/` 等运行中后端/用户策略文件不在自动修复范围，需要改它们时标 `needs_user`。",
            "- 这是离线修复会话：不要调用 computer-use/CUA、不要调用 twin HTTP、不要启动或关闭游戏、不要领资源、不要重跑真实 Flow。真实重跑由外层调度器决定。",
            "- 当前后端进程不会热加载已导入的模块。修复必须对**下一次新 worker 任务**生效：优先修 `scripts/sp_ok_worker.py` 以及每次启动都重新读取的脚本/配置。"
            "需要修改已加载的后端服务代码才能修的问题，标为 `needs_user`，不要声称已修好，也不要建议自动重跑。",
            "- 只能做与这次失败直接相关的最小改动。禁止修改 `flows/sp-daily.json` 的步骤顺序、体力/领取设置、`2x` 倍率、领取开关、调度时间，禁止扩大领取范围，禁止改本自动修复 hook 本身。",
            "- 不要把日志或截图里的账号/UID/余额等原文抄进仓库文件，也不要提交原始截图或完整日志；在故障单目录里本地引用即可。",
            "- 不要执行 `git commit` 或 `git push`；外层会保存证据并决定。现有历史/其它改动不要回滚。",
            "- 不要为了验证而再进行真实游戏操作。允许用 Python 模拟、读已有日志、运行 `python -m py_compile`、单元测试、`git diff --check`。",
            "",
            "## 必须完成的决策文件",
            f"验证后把**严格合法的 JSON**写入 `{decision_path}`（不要只在正文里说）。字段：",
            '{"status":"fixed|not_fixed|needs_user","summary":"...","root_cause":"...",'
            '"changed_files":["..."],"checks":[{"command":"...","exit_code":0}],'
            '"retry_recommended":true}',
            "",
            "- `fixed` 必须同时满足：找到根因、代码已实际改动、至少一项离线检查 `exit_code=0`，且 `retry_recommended` 为 true 才会被外层自动重跑。",
            "- 任何不确定、只是偶发想再试一次、需要改用户策略/后端热加载/游戏外因的情况：`status` 用 `needs_user` 或 `not_fixed`，`retry_recommended` 必须 false。",
            "- 如果你改动的是 `scripts/sp_ok_worker.py`，确认它在下一次 worker 进程会加载；并在 `checks` 里写真实命令和退出码。",
            "",
            "完成后简要说明根因、改动、验证结果和是否建议重跑。",
        ]
        return "\n".join(lines) + "\n"


auto_repair_service = AutoRepairService()
