"""Offline tests for the failure -> DSH repair -> one retry hook.

These tests never call a model, a game, or run_service.start_flow_run.
The DSH subprocess is represented by an injected runner that writes the same
decision artifact the real prompt requests.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.services.auto_repair_service import (  # noqa: E402
    RETRY_TRIGGER_PREFIX,
    AutoRepairService,
    is_allowed_repair_path,
    parse_dsh_jsonl,
    validate_decision,
)


def _decision(status: str = "fixed", retry: bool = True) -> dict:
    return {
        "status": status,
        "summary": "test repair",
        "root_cause": "test cause",
        "changed_files": ["backend/tests/test_auto_repair.py"],
        "checks": [{"command": "python -m py_compile x.py", "exit_code": 0}],
        "retry_recommended": retry,
    }


class AutoRepairContractTests(unittest.TestCase):
    def test_dsh_json_stream(self) -> None:
        parsed = parse_dsh_jsonl(
            '{"type":"session","sessionId":"session-abc"}\n'
            '{"type":"status","phase":"step_start"}\n'
            '{"type":"final","sessionId":"session-abc","reason":{"kind":"completed"},"text":"ok"}\n'
        )
        self.assertEqual(parsed["session_id"], "session-abc")
        self.assertEqual(parsed["final_reason"], "completed")
        self.assertEqual(parsed["final_text"], "ok")

    def test_fixed_requires_files_and_passing_check(self) -> None:
        self.assertIsNone(validate_decision(_decision()))
        bad = _decision()
        bad["changed_files"] = []
        self.assertIsNotNone(validate_decision(bad))
        bad = _decision()
        bad["checks"] = []
        self.assertIsNotNone(validate_decision(bad))
        bad = _decision()
        bad["checks"][0]["exit_code"] = 1
        self.assertIsNotNone(validate_decision(bad))
        self.assertIsNone(validate_decision(_decision("needs_user", False)))
        self.assertIsNotNone(validate_decision({"status": "fixed"}))

    def test_automatic_repair_path_scope(self) -> None:
        self.assertTrue(is_allowed_repair_path("scripts/sp_ok_worker.py"))
        self.assertTrue(is_allowed_repair_path("docs/silver-palace/README.md"))
        self.assertTrue(is_allowed_repair_path("backend/tests/test_auto_repair.py"))
        self.assertTrue(is_allowed_repair_path("AGENTS.md"))
        self.assertFalse(is_allowed_repair_path("flows/sp-daily.json"))
        self.assertFalse(is_allowed_repair_path("backend/app/services/run_service.py"))
        self.assertFalse(is_allowed_repair_path("scripts/../flows/sp-daily.json"))


class AutoRepairLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.retry_calls: list[tuple[str, str, str]] = []
        self.dsh_calls: list[str] = []
        self.dsh_result = {"returncode": 0, "final_reason": "completed", "session_id": "session-test"}
        self.decision: dict | None = _decision()
        self.service = AutoRepairService(
            base_dir=Path(self._tmp.name),
            project_root=ROOT,
            config_override={
                "enabled": True,
                "flow_ids": ["sp-daily"],
                "scheduled_only": True,
                "daily_limit": 2,
                "dsh_patch": "scripts/dsh_repair_profile.yml",
                "dsh_profile": "sp-repair",
            },
            dsh_runner=self._fake_dsh,
            retry_runner=self._fake_retry,
            synchronously=True,
        )
        self.service._git = lambda args: "basehead"
        self.service._validate_workspace = lambda head: (True, "", ["scripts/sp_ok_worker.py"])

    def _fake_dsh(self, directory: str, prompt: str, config: dict, incident_dir: Path) -> dict:
        self.dsh_calls.append(directory)
        if self.decision is not None:
            (Path(directory) / "repair-decision.json").write_text(
                json.dumps(self.decision, ensure_ascii=False), encoding="utf-8"
            )
        assert "不要操作游戏" in prompt
        return dict(self.dsh_result)

    def _fake_retry(self, flow_id: str, trigger: str, after_action: str) -> dict:
        self.retry_calls.append((flow_id, trigger, after_action))
        return {"id": "retry-run-1", "flow_id": flow_id, "trigger": trigger}

    @staticmethod
    def _failed_run(run_id: str = "20261227-220000-tests") -> dict:
        return {
            "id": run_id,
            "flow_id": "sp-daily",
            "flow_name": "白银之城每日流程",
            "trigger": "schedule:白银之城每日流程（22:00）",
            "status": "failed",
            "error": None,
            "started_at": "2026-12-27T22:00:00+08:00",
            "finished_at": "2026-12-27T22:05:00+08:00",
            "log_dir": str(ROOT / ".tools" / "flow-runs" / run_id),
            "target": "twin",
            "plan": {"after_action": "disconnect"},
            "steps": [
                {
                    "index": 2, "task": "sp.target_training", "title": "清体力",
                    "phase": "steps", "status": "failed", "attempts": 1,
                    "detail": "领奖导航失败", "log_file": "02.log",
                }
            ],
        }

    def test_only_scheduled_sp_failures_are_eligible(self) -> None:
        manual = self._failed_run("manual")
        manual["trigger"] = "manual"
        self.assertFalse(self.service.on_run_finished(manual))
        ok = self._failed_run("completed")
        ok["status"] = "completed"
        self.assertFalse(self.service.on_run_finished(ok))
        other = self._failed_run("other-flow")
        other["flow_id"] = "other-flow"
        self.assertFalse(self.service.on_run_finished(other))
        self.assertEqual(self.dsh_calls, [])

    def test_real_failure_queues_one_dsh_session_and_one_retry(self) -> None:
        run = self._failed_run()
        self.assertTrue(self.service.on_run_finished(run))
        self.assertEqual(len(self.dsh_calls), 1)
        self.assertEqual(self.retry_calls, [("sp-daily", RETRY_TRIGGER_PREFIX + run["id"], "disconnect")])
        state = json.loads((Path(self._tmp.name) / "incidents" / run["id"] / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["stage"], "retry_started")
        self.assertEqual(state["retry_run_id"], "retry-run-1")
        self.assertEqual(state["changed_files"], ["scripts/sp_ok_worker.py"])
        # A duplicate callback for the same original run is a no-op.
        self.assertFalse(self.service.on_run_finished(run))
        self.assertEqual(len(self.dsh_calls), 1)
        # The retry has a distinctive trigger.  Its failure is recorded but
        # never starts a second DSH session/retry.
        retry_failed = dict(run, id="retry-run-1", trigger=RETRY_TRIGGER_PREFIX + run["id"], status="failed")
        self.assertFalse(self.service.on_run_finished(retry_failed))
        self.assertEqual(len(self.dsh_calls), 1)
        self.assertEqual(len(self.retry_calls), 1)
        state = json.loads((Path(self._tmp.name) / "incidents" / run["id"] / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["stage"], "retry_failed")
        self.assertEqual(state["outcome"], "escalated")

    def test_retry_success_marks_resolved(self) -> None:
        run = self._failed_run()
        self.assertTrue(self.service.on_run_finished(run))
        success = dict(run, id="retry-run-1", trigger=RETRY_TRIGGER_PREFIX + run["id"], status="completed")
        self.assertFalse(self.service.on_run_finished(success))
        state = json.loads((Path(self._tmp.name) / "incidents" / run["id"] / "state.json").read_text(encoding="utf-8"))
        self.assertEqual((state["stage"], state["outcome"]), ("resolved", "resolved"))

    def test_non_fixed_or_missing_decision_never_retries(self) -> None:
        self.decision = _decision("needs_user", False)
        run = self._failed_run("needs-user")
        self.assertTrue(self.service.on_run_finished(run))
        self.assertEqual(self.retry_calls, [])
        state = json.loads((Path(self._tmp.name) / "incidents" / run["id"] / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["stage"], "repair_not_authorized")

        self.decision = None
        run2 = self._failed_run("missing-decision")
        self.assertTrue(self.service.on_run_finished(run2))
        self.assertEqual(self.retry_calls, [])

    def test_daily_limit_blocks_subsequent_failures(self) -> None:
        self.service._config_override["daily_limit"] = 1
        first = self._failed_run("first")
        self.assertTrue(self.service.on_run_finished(first))
        self.assertEqual(len(self.dsh_calls), 1)
        second = self._failed_run("second")
        self.assertFalse(self.service.on_run_finished(second))
        self.assertEqual(len(self.dsh_calls), 1)
        state = json.loads((Path(self._tmp.name) / "incidents" / "second" / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["stage"], "blocked_daily_limit")


class AutoRepairWorkspaceValidationTests(unittest.TestCase):
    def _git(self, repo: Path, *args: str) -> str:
        proc = subprocess.run(
            ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],
            cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        return proc.stdout.strip()

    def test_changed_python_in_scope_compiles_and_out_of_scope_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "repo"
            repo.mkdir()
            self._git(repo, "init", "-q")
            # Reproduce the Windows CRLF working tree that caught the first
            # end-to-end self-test: ``git diff --check`` must not reject it.
            self._git(repo, "config", "core.autocrlf", "false")
            (repo / "scripts").mkdir()
            (repo / "flows").mkdir()
            (repo / ".gitignore").write_text("__pycache__/\n*.pyc\n", encoding="utf-8")
            (repo / "scripts" / "worker.py").write_text("print('ok')\n", encoding="utf-8")
            (repo / "flows" / "sp-daily.json").write_text("{}\n", encoding="utf-8")
            self._git(repo, "add", ".")
            self._git(repo, "commit", "-q", "-m", "base")
            base = self._git(repo, "rev-parse", "HEAD")
            service = AutoRepairService(
                base_dir=tmp_path / "state", project_root=repo,
                config_override={"enabled": True, "dsh_patch": "scripts/dsh_repair_profile.yml"},
            )
            (repo / "scripts" / "worker.py").write_text("print('fixed')\n", encoding="utf-8")
            ok, reason, changed = service._validate_workspace(base)
            self.assertTrue(ok, reason)
            self.assertEqual(changed, ["scripts/worker.py"])

            self._git(repo, "reset", "--hard", "-q", base)
            (repo / "flows" / "sp-daily.json").write_text('{"changed":true}\n', encoding="utf-8")
            ok, reason, changed = service._validate_workspace(base)
            self.assertFalse(ok)
            self.assertIn("自动修复只允许", reason)
            self.assertEqual(changed, ["flows/sp-daily.json"])


class AutoRepairVisionPromptTests(unittest.TestCase):
    def test_prompt_lists_local_vision_diagnostics_as_auxiliary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            run_dir = directory / "run"
            run_dir.mkdir()
            vision = run_dir / "02-ok-spa-sp-target_training.vision.json"
            vision.write_text("{}", encoding="utf-8")
            service = AutoRepairService(
                base_dir=directory / "state",
                project_root=ROOT,
                config_override={"enabled": False},
            )
            incident = {
                "incident_id": self.id(),
                "run_id": "test-run",
                "flow_id": "sp-daily",
                "trigger": "schedule:test",
                "status": "failed",
                "error": None,
                "steps": [],
                "run_dir": str(run_dir),
            }
            prompt = service._build_prompt(incident, directory)
            self.assertIn(str(vision), prompt)
            self.assertIn("只读辅助", prompt)
            self.assertIn("不能据此自动点击", prompt)


if __name__ == "__main__":
    unittest.main()
