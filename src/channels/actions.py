"""Allowlisted resource snapshots and existing domain services for remote work."""

import json
import time

from src.agent.llm_client import LLMClient
from src.agent.rag import RAGService
from src.agent.research_team import ResearchTeam
from src.core.task_control import cancel_lease
from src.engine.backtest.runner import BacktestRunner
from src.observability.instrumentation import traced
from src.scheduler.executor import SchedulerService
from src.strategy.parameters import StrategyParameters

from .privacy import safe_text
from .store import digest


class PlatformActions:
    def __init__(self, store):
        self.store, self.repo = store, store.repo

    def template(self, binding, name):
        if name not in json.loads(binding["templates"]) or name not in self.store.cfg["templates"]:
            raise PermissionError("Template is not granted")
        spec = self.store.cfg["templates"][name]
        kind, payload = spec["kind"], spec["payload"]
        if kind == "backtest":
            resource = StrategyParameters(self.repo).resolve(
                int(payload["strategy_id"]), payload.get("params"), payload.get("parameter_profile")
            )
        elif kind == "research":
            resource = self.repo.get("backtest_tasks", int(payload["backtest_id"]))
            if payload.get("workflow", "backtest_review") not in {"backtest_review", "etf_review"}:
                raise ValueError("Research workflow not allowed")
        elif kind == "job":
            resource = self.safe_job(int(payload["job_id"]))
        else:
            raise ValueError("Template kind not allowed")
        preview = {**payload}
        if kind == "backtest":
            preview["resolved_params"] = resource["resolved_params"]
        return {"op": "run", "name": name, "snapshot": digest([spec, resource]), "parameters": preview}

    def safe_job(self, job_id):
        job = self.repo.get("scheduled_jobs", job_id)
        if job["job_type"] not in self.store.cfg["safe_job_types"]:
            raise PermissionError("Job type not allowed remotely")
        return job

    def schedule(self, binding, job_id, enabled):
        job = self.safe_job(job_id)
        allowed = [
            self.store.cfg["templates"][name]
            for name in json.loads(binding["templates"])
            if name in self.store.cfg["templates"]
        ]
        if not any(spec["kind"] == "job" and int(spec["payload"]["job_id"]) == job_id for spec in allowed):
            raise PermissionError("Schedule is not granted")
        return {"op": "schedule", "job_id": job_id, "enabled": enabled, "snapshot": digest(job)}

    def validate(self, binding, action):
        permission = {
            "run": "run",
            "cancel": "cancel",
            "schedule": "schedule",
            "ask": "ask",
            "kb": "ask",
            "plan_job": "plan_job",
        }.get(action["op"])
        if permission is None:
            raise PermissionError("Remote operation is unavailable")
        self.store.authorize(binding["id"], permission)
        if action["op"] == "run" and self.template(binding, action["name"]) != action:
            raise PermissionError("Template changed; request a new confirmation")
        if action["op"] == "schedule" and self.schedule(binding, action["job_id"], action["enabled"]) != action:
            raise PermissionError("Schedule changed; request a new confirmation")
        if action["op"] == "cancel":
            self.store.owned_request(binding["id"], action["request_id"])
        if action["op"] == "kb" and action["library"] not in json.loads(binding["libraries"]):
            raise PermissionError("Knowledge library is not granted")
        if action["op"] == "plan_job":
            from src.scheduler.assistant import assistant_config

            if set(action) != {"op", "text"} or not 1 <= len(action["text"]) <= assistant_config()["request_chars"]:
                raise ValueError("Invalid schedule draft request")

    @traced("agent.channel_action", "agent")
    def execute(self, request_id):
        record = self.store.db.query_one("SELECT * FROM channel_requests WHERE id=?", (request_id,))
        if not record:
            raise ValueError("Unknown request")
        binding, action = self.store.binding(record["binding_id"]), json.loads(record["action"])
        if binding["revision"] != record["grant_revision"]:
            raise InterruptedError("Binding grants changed")
        self.validate(binding, action)
        started = time.monotonic()

        def cancelled():
            current = self.store.owned_request(binding["id"], request_id)
            return bool(
                current["cancel_requested"]
                or time.monotonic() - started > self.store.cfg["runtime"]["request_timeout_seconds"]
            )

        if cancelled():
            raise InterruptedError("Request cancelled")
        op = action["op"]
        if op in {"ask", "kb"}:
            response = self._answer(binding, action)
        elif op == "plan_job":
            from src.scheduler.assistant import ScheduleAssistant

            draft = ScheduleAssistant(self.repo).generate(action["text"], binding=binding)
            response = draft.get("clarification") or self.store.cfg["messages"]["schedule_draft"].format(**draft)
        elif op == "schedule":
            result = SchedulerService(self.repo).enable(action["job_id"], action["enabled"])
            response = json.dumps({"job_id": result["id"], "enabled": result["enabled"]})
        elif op == "cancel":
            response = self._cancel(binding, action)
        else:
            response = self._run(request_id, binding, action, cancelled)
        if cancelled():
            raise InterruptedError("Request cancelled or permission revoked")
        return safe_text(response, self.store.cfg["runtime"]["output_chars"])

    def _answer(self, binding, action):
        session_id = digest([binding["channel"], binding["sender"], binding["conversation"]])
        if action["op"] == "kb":
            answer = RAGService(repo=self.repo, llm=LLMClient(self.repo)).ask(
                {
                    "library_name": action["library"],
                    "question": action["text"],
                    "session_id": session_id,
                    "context_turns": self.store.cfg["runtime"]["history_turns"],
                }
            )
            refs = "\n".join(f"[{ref['citation']}] {ref['title']}" for ref in answer["references"])
            return answer["answer"] + ("\n" + refs if refs else "")
        rows = self.store.db.query(
            "SELECT action,response FROM channel_requests WHERE binding_id=? AND status='completed' "
            "ORDER BY created DESC LIMIT ?",
            (binding["id"], self.store.cfg["runtime"]["history_turns"]),
        )
        history = []
        for row in reversed(rows):
            prior = json.loads(row["action"])
            if prior.get("op") == "ask":
                history.extend(
                    [{"role": "user", "content": prior["text"]}, {"role": "assistant", "content": row["response"]}]
                )
        prompt = self.store.cfg["prompts"]["assistant"] + "\n\n" + action["text"]
        return LLMClient(self.repo).complete(
            prompt, history=history, timeout_seconds=self.store.cfg["runtime"]["request_timeout_seconds"]
        )["text"]

    def _cancel(self, binding, action):
        target = self.store.owned_request(binding["id"], action["request_id"])
        if target["status"] in {"accepted", "running"}:
            self.store.db.execute("UPDATE channel_requests SET cancel_requested=1 WHERE id=?", (target["id"],))
            if target["kind"] == "backtest" and target["task_id"]:
                cancel_lease("backtest", target["task_id"], self.repo)
        return self.store.cfg["messages"]["cancelled"].format(request_id=target["id"])

    def _run(self, request_id, binding, action, cancelled):
        spec = self.store.cfg["templates"][action["name"]]
        kind, payload = spec["kind"], spec["payload"]
        if kind == "backtest":
            runner = BacktestRunner(self.repo)
            task = runner.create(payload, deferred=True)
            self.store.update_request(request_id, "running", kind=kind, task_id=task["task_id"])

            def checkpoint():
                if cancelled():
                    raise InterruptedError("Remote request cancelled")

            runner.execute(task["task_id"], checkpoint=checkpoint)
            result = runner.detail(task["task_id"])
            return json.dumps({"task_id": task["task_id"], "status": result["status"]}, ensure_ascii=False)
        if kind == "research":
            result = ResearchTeam(self.repo).run(
                int(payload["backtest_id"]),
                payload["objective"],
                payload.get("model_id"),
                payload.get("workflow", "backtest_review"),
                cancelled=cancelled,
            )
            self.store.update_request(request_id, "running", kind=kind, task_id=result["run_id"])
            return json.dumps(
                {key: result.get(key) for key in ("run_id", "status", "summary", "verdict")}, ensure_ascii=False
            )
        result = SchedulerService(self.repo).trigger(int(payload["job_id"]), trigger_type="channel")
        self.store.update_request(request_id, "running", kind=kind, task_id=result["id"])
        return json.dumps(
            {"execution_id": result["id"], "status": result["status"], "summary": result["result_summary"]},
            ensure_ascii=False,
        )
