"""Flow run orchestration, real-time progress polling, history/log/screenshot inspection, and DingTalk notifications."""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

from app.core.events import event_bus
from app.core.flow_pause import FlowPause
from app.core.paths import FLOW_RUNS_DIR, SESSION_LABELS, SessionTarget, ensure_dirs
from app.core.storage import storage, utc_now_iso
from app.services.catalog_service import catalog_service
from app.services.auto_repair_service import auto_repair_service
from app.services.flow_service import flow_service
from app.services.twin_controller import twin_controller


def _send_dingtalk(webhook: str, text: str) -> None:
    url = (webhook or "").strip()
    if not url:
        return
    try:
        with httpx.Client(timeout=10.0) as client:
            client.post(url, json={"msgtype": "text", "text": {"content": text}})
    except Exception:
        pass


class RunService:
    def __init__(self) -> None:
        ensure_dirs()
        self._lock = threading.Lock()
        self._active_run_ids: dict[SessionTarget, str | None] = {"twin": None, "desktop": None}

    @property
    def active_run_ids(self) -> dict[SessionTarget, str | None]:
        with self._lock:
            return self._active_run_ids.copy()

    @property
    def active_run_id(self) -> str | None:
        return self.active_run_ids["twin"]

    def start_flow_run(
        self,
        *,
        flow_id: str | None = None,
        inline_flow: dict[str, Any] | None = None,
        single_step: dict[str, Any] | None = None,
        trigger: str = "manual",
        after_action: str = "keep",
        target: SessionTarget = "twin",
    ) -> dict[str, Any]:
        if target not in ("twin", "desktop"):
            raise ValueError("运行目标须为主桌面或分身。")
        if target == "desktop" and after_action in ("disconnect", "stop"):
            raise ValueError("关闭或断开会话的收尾动作仅适用于分身。")
        with self._lock:
            if self._active_run_ids[target] is not None:
                raise RuntimeError(f"{SESSION_LABELS[target]}已有任务运行，请先等待结束或停止。")

            if single_step is not None:
                node_meta = catalog_service.find_node(single_step.get("tool"), single_step["task"])
                title = single_step.get("title") or (node_meta["title"] if node_meta else single_step["task"])
                flow_doc = {
                    "id": None,
                    "name": f"单节点试跑：{title}",
                    "steps": [
                        {
                            "id": "single_1",
                            "tool": single_step.get("tool") or (node_meta["tool_id"] if node_meta else "ok-nte"),
                            "task": single_step["task"],
                            "title": title,
                            "enabled": True,
                            "on_error": "stop",
                            "retry": int(single_step.get("retry", 0)),
                            "timeout_sec": single_step.get(
                                "timeout_sec",
                                node_meta.get("default_timeout_sec", 900) if node_meta else 900,
                            ),
                            "config_overrides": dict(single_step.get("config_overrides") or {}),
                        }
                    ],
                    "finally": [],
                }
            elif inline_flow is not None:
                flow_doc = inline_flow
            elif flow_id is not None:
                flow_doc = flow_service.get_flow(flow_id)
            else:
                raise ValueError("必须提供 flow_id、inline_flow 或 single_step。")

            run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}"
            run_dir = FLOW_RUNS_DIR / run_id
            run_dir.mkdir(parents=True, exist_ok=True)
            settings = storage.get_settings()

            plan = {
                "run_id": run_id,
                "name": flow_doc["name"],
                "target": target,
                "after_action": after_action,
                "pause_supported": True,
                "run_dir": str(run_dir),
                "steps": flow_doc.get("steps") or [],
                "finally": flow_doc.get("finally") or [],
                "settings": settings,
            }
            plan_file = run_dir / "plan.json"
            plan_file.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

            run_record = storage.create_run(
                run_id=run_id,
                flow_id=flow_doc.get("id"),
                flow_name=flow_doc["name"],
                trigger=trigger,
                log_dir=str(run_dir),
                plan=plan,
            )
            self._active_run_ids[target] = run_id

        run_record = self._with_pause_state(run_record)
        event_bus.emit_sync("run.updated", run_record)
        threading.Thread(
            target=self._execute_thread,
            args=(run_id, plan_file, run_dir, settings, after_action, target),
            daemon=True,
        ).start()
        return run_record

    def recover_runs(self) -> None:
        """Reattach the web service to workers that survived its restart."""
        for record in storage.unfinished_runs():
            target = record["target"]
            run_id = record["id"]
            current = twin_controller.get_status(target) if target in SESSION_LABELS else {}
            session_id = current.get("session_id")
            if not current.get("agent_online") or current.get("active_run_id") != run_id or session_id is None:
                storage.update_run(
                    run_id, status="failed", finished_at=utc_now_iso(), error="服务重启时未找到对应的会话任务。"
                )
                continue

            plan = record["plan"]
            run_dir = Path(record["log_dir"] or FLOW_RUNS_DIR / run_id)
            after_action = plan.get("after_action")
            if after_action is None and record["trigger"].startswith("schedule:"):
                schedule = next((s for s in storage.list_schedules() if s.get("last_run_id") == run_id), None)
                after_action = schedule.get("after_action") if schedule else None
            with self._lock:
                self._active_run_ids[target] = run_id
            threading.Thread(
                target=self._execute_thread,
                args=(run_id, run_dir / "plan.json", run_dir, plan.get("settings") or {},
                      after_action or "keep", target, session_id),
                daemon=True,
            ).start()

    def _execute_thread(
        self,
        run_id: str,
        plan_file: Path,
        run_dir: Path,
        settings: dict[str, Any],
        after_action: str,
        target: SessionTarget,
        current_session_id: int | None = None,
    ) -> None:
        steps_state: list[dict[str, Any]] = []
        final_status = "failed"
        error_msg: str | None = None
        try:
            agent = twin_controller.agent_address(target)
            target_name = SESSION_LABELS[target]
            session_id = current_session_id
            if session_id is None:
                stop_flag = run_dir / "run.stop"
                if stop_flag.exists():
                    final_status = "cancelled"
                    return
                status = twin_controller.get_status(target)
                if target == "twin" and status["state"] != "active" and settings.get("auto_start_twin_on_run", True):
                    event_bus.emit_sync("run.log", {"run_id": run_id, "line": "正在连接桌面分身..."})
                session_id = twin_controller.prepare_agent(
                    target, auto_start_twin=settings.get("auto_start_twin_on_run", True)
                )
                if stop_flag.exists():
                    final_status = "cancelled"
                    return

                with httpx.Client(timeout=15.0, trust_env=False) as client:
                    r = client.post(
                        f"{agent}/flow/start",
                        json={
                            "run_id": run_id, "plan_file": str(plan_file),
                            "run_dir": str(run_dir), "session_id": session_id,
                        },
                    )
                    if r.status_code != 200:
                        raise RuntimeError(f"无法在{target_name}启动流程：{r.text}")

            cursor = 0
            failures = 0
            control = FlowPause(run_dir)
            last_pause_state = None
            while True:
                time.sleep(0.5)
                try:
                    with httpx.Client(timeout=5.0, trust_env=False) as client:
                        res = client.get(f"{agent}/flow/events", params={"run_id": run_id, "cursor": cursor})
                        res.raise_for_status()
                        payload = res.json()
                    failures = 0
                except (httpx.HTTPError, ValueError):
                    failures += 1
                    current = twin_controller.get_status(target)
                    if current["session_id"] != session_id or failures >= 4:
                        error_msg = f"{target_name}执行代理已断开。"
                        break
                    continue

                cursor = payload.get("next_cursor", cursor)
                for ev in payload.get("events", []):
                    etype = ev.get("event")
                    if etype in ("step_start", "step_done", "step_retry"):
                        rec = ev.get("record")
                        if rec:
                            idx = rec["index"]
                            replaced = False
                            for i, old in enumerate(steps_state):
                                if old["index"] == idx:
                                    steps_state[i] = rec
                                    replaced = True
                                    break
                            if not replaced:
                                steps_state.append(rec)
                            updated = storage.update_run(run_id, steps=steps_state)
                            if updated:
                                event_bus.emit_sync("run.updated", self._with_pause_state(updated))
                            if etype == "step_retry":
                                event_bus.emit_sync("run.log", {"run_id": run_id, "line": f"[{rec['title']}] {ev.get('detail', '')}"})
                    elif etype == "flow_done":
                        final_status = ev.get("status", "completed")
                        if ev.get("steps"):
                            steps_state = ev["steps"]
                    elif etype == "log":
                        event_bus.emit_sync("run.log", {"run_id": run_id, "line": ev.get("line", "")})

                pause_state = control.state()
                if pause_state != last_pause_state:
                    last_pause_state = pause_state
                    updated = storage.get_run(run_id)
                    if updated:
                        event_bus.emit_sync("run.updated", self._with_pause_state(updated))

                if payload.get("done"):
                    if final_status == "failed" and payload.get("exit_code") == 0:
                        final_status = "completed"
                    elif payload.get("exit_code") == 130:
                        final_status = "cancelled"
                    break

        except Exception as exc:
            error_msg = str(exc) or type(exc).__name__
            final_status = "failed"
        finally:
            try:
                finished = storage.update_run(
                    run_id,
                    status=final_status,
                    steps=steps_state,
                    finished_at=utc_now_iso(),
                    error=error_msg,
                )
                if target == "twin":
                    try:
                        if after_action == "disconnect":
                            twin_controller.disconnect()
                        elif after_action == "stop":
                            twin_controller.stop()
                    except Exception:
                        pass
            finally:
                with self._lock:
                    self._active_run_ids[target] = None
            event_bus.emit_sync("run.updated", finished)

            # Optional DingTalk notification
            if settings.get("dingtalk_webhook") and finished:
                summary_lines = [
                    f"【多游戏自动化】{finished['flow_name']} - {final_status}",
                    *(f"- {s['title']}: [{s['status']}] {s.get('detail', '')}" for s in steps_state),
                ]
                if error_msg:
                    summary_lines.append(f"异常：{error_msg}")
                _send_dingtalk(settings["dingtalk_webhook"], "\n".join(summary_lines))

            # Failure hook: enqueue a bounded DSH repair incident.  It runs in
            # its own thread and must never block or fail Flow finalization.
            if finished:
                try:
                    auto_repair_service.on_run_finished(finished)
                except Exception:
                    pass

    @staticmethod
    def _with_pause_state(run: dict[str, Any]) -> dict[str, Any]:
        if run["status"] == "running" and run.get("log_dir") and run["plan"].get("pause_supported"):
            folder = Path(run["log_dir"])
            if not (folder / "run.stop").exists():
                return {**run, "pause_state": FlowPause(folder).state()}
        return run

    def set_run_paused(self, run_id: str, paused: bool) -> dict[str, Any]:
        with self._lock:
            if run_id not in self._active_run_ids.values():
                raise RuntimeError("此流程已经结束。")
            run = storage.get_run(run_id)
            if not run or not run.get("log_dir"):
                raise RuntimeError("找不到流程运行目录。")
            if run["status"] != "running":
                raise RuntimeError("此流程已经结束。")
            folder = Path(run["log_dir"])
            if (folder / "run.stop").exists():
                raise RuntimeError("此流程正在停止。")
            if not run["plan"].get("pause_supported"):
                raise RuntimeError("此流程启动时的执行器尚未支持暂停。")
            control = FlowPause(folder)
            if paused and control.finalizing.exists():
                raise RuntimeError("流程已进入收尾步骤。")
            control.set_requested(paused)
            if paused and control.finalizing.exists() and control.state() != "paused":
                control.set_requested(False)
                raise RuntimeError("流程已进入收尾步骤。")
            updated = self._with_pause_state(run)
        event_bus.emit_sync("run.updated", updated)
        return updated

    def stop_active_run(self, target: SessionTarget = "twin") -> dict[str, Any]:
        run_id = self.active_run_ids[target]
        if not run_id:
            return {"ok": True, "message": f"{SESSION_LABELS[target]}没有正在运行的任务。"}
        run = storage.get_run(run_id)
        if not run or not run.get("log_dir"):
            return {"ok": False, "message": "找不到任务运行目录。"}
        try:
            (Path(run["log_dir"]) / "run.stop").touch()
        except OSError as exc:
            return {"ok": False, "message": f"发送停止信号失败：{exc}"}
        return {"ok": True, "run_id": run_id, "message": f"已发送{SESSION_LABELS[target]}任务停止信号。"}

    def list_runs(self, limit: int = 40) -> list[dict[str, Any]]:
        db_runs = storage.list_runs(limit=limit)
        seen = {r["id"] for r in db_runs}
        # Also surface recent legacy runs from .tools/flow-runs so user has full history
        legacy: list[dict[str, Any]] = []
        if FLOW_RUNS_DIR.is_dir():
            for d in sorted(FLOW_RUNS_DIR.iterdir(), key=lambda p: p.name, reverse=True):
                if not d.is_dir() or d.name in seen:
                    continue
                fj = d / "flow.json"
                if not fj.is_file():
                    continue
                try:
                    data = json.loads(fj.read_text(encoding="utf-8-sig"))
                    steps = data.get("steps") or []
                    st = "completed"
                    if any(s.get("status") == "cancelled" for s in steps):
                        st = "cancelled"
                    elif any(s.get("status") in ("failed", "unconfirmed") for s in steps):
                        st = "failed"
                    legacy.append(
                        {
                            "id": d.name,
                            "flow_id": None,
                            "flow_name": data.get("name") or d.name,
                            "trigger": "cli",
                            "target": data.get("target", "twin"),
                            "status": st,
                            "started_at": datetime.fromtimestamp(d.stat().st_mtime).isoformat(timespec="seconds"),
                            "finished_at": datetime.fromtimestamp(fj.stat().st_mtime).isoformat(timespec="seconds"),
                            "log_dir": str(d),
                            "steps": steps,
                            "plan": {},
                            "error": None,
                        }
                    )
                    if len(db_runs) + len(legacy) >= limit:
                        break
                except Exception:
                    continue
        merged = db_runs + legacy
        merged.sort(key=lambda r: r["started_at"], reverse=True)
        return [self._with_pause_state(run) for run in merged[:limit]]

    def get_run_detail(self, run_id: str) -> dict[str, Any]:
        run = storage.get_run(run_id)
        if not run:
            d = FLOW_RUNS_DIR / run_id
            if not d.is_dir():
                raise FileNotFoundError(f"运行记录不存在: {run_id}")
            fj = d / "flow.json"
            data = json.loads(fj.read_text(encoding="utf-8-sig")) if fj.is_file() else {}
            run = {
                "id": run_id,
                "flow_id": None,
                "flow_name": data.get("name") or run_id,
                "trigger": "cli",
                "status": "completed",
                "started_at": datetime.fromtimestamp(d.stat().st_mtime).isoformat(timespec="seconds"),
                "finished_at": None,
                "log_dir": str(d),
                "steps": data.get("steps") or [],
                "plan": {},
                "error": None,
            }
        log_dir = Path(run["log_dir"]) if run.get("log_dir") else (FLOW_RUNS_DIR / run_id)
        logs = sorted(p.name for p in log_dir.glob("*.log")) if log_dir.is_dir() else []
        screenshots: list[str] = []
        if log_dir.is_dir():
            for ext in ("*.png", "*.jpg", "*.jpeg"):
                for img in log_dir.rglob(ext):
                    screenshots.append(str(img.relative_to(log_dir)).replace("\\", "/"))
        run["log_files"] = logs
        run["screenshots"] = sorted(screenshots)[:60]
        return self._with_pause_state(run)

    def read_log_file(self, run_id: str, filename: str, tail_bytes: int = 120000) -> str:
        log_dir = (FLOW_RUNS_DIR / run_id).resolve()
        target = (log_dir / filename).resolve()
        if log_dir not in target.parents or not target.is_file():
            raise FileNotFoundError("日志文件不存在。")
        raw = target.read_bytes()
        if len(raw) > tail_bytes:
            raw = raw[-tail_bytes:]
        return raw.decode("utf-8", errors="replace")


run_service = RunService()
