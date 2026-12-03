"""Generate and explicitly approve bounded job drafts."""

import json
import re
import time
from functools import lru_cache
from typing import Literal
from uuid import uuid4

import yaml
from json_repair import loads
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.agent.llm_client import LLMClient
from src.core.config import PROJECT_ROOT
from src.core.repository import Repository

from .cron import WEEKDAYS, next_run_iso
from .executor import SchedulerService, _reload_runtime_jobs


@lru_cache(maxsize=1)
def assistant_config():
    path = PROJECT_ROOT / "egs/config/operations/schedule_assistant.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


class ScheduleDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80, pattern=r"^[^\x00-\x1f<>]+$")
    job_type: str
    cadence: Literal["daily", "weekdays", "weekly", "interval"]
    hour: int | None = Field(ge=0, le=23)
    minute: int | None = Field(ge=0, le=59)
    weekday: int | None = Field(ge=1, le=7)
    interval_minutes: int | None


def schedule_cron(draft: ScheduleDraft) -> str:
    if draft.cadence == "interval":
        interval = draft.interval_minutes
        if interval not in assistant_config()["interval_minutes"] or any(
            value is not None for value in (draft.hour, draft.minute, draft.weekday)
        ):
            raise ValueError("Unsupported schedule interval.")
        return "0 * * * *" if interval == 60 else f"*/{interval} * * * *"
    if (
        draft.hour is None
        or draft.minute is None
        or draft.interval_minutes is not None
        or (draft.cadence == "weekly") != (draft.weekday is not None)
    ):
        raise ValueError("The schedule needs a valid local time and recurrence.")
    # Asia/Shanghai is UTC+08:00 for all future schedules supported by this form.
    rollover, utc_hour = divmod(draft.hour - 8, 24)
    weekdays = {
        "daily": "*",
        "weekdays": "sun,mon,tue,wed,thu" if rollover else "mon-fri",
        "weekly": WEEKDAYS[(draft.weekday + rollover) % 7] if draft.weekday else "*",
    }
    return f"{draft.minute} {utc_hour} * * {weekdays[draft.cadence]}"


class ScheduleAssistant:
    def __init__(self, repo=None):
        self.repo = repo or Repository()
        self.config = assistant_config()

    def generate(self, request, model_id=None, *, binding=None):
        text = str(request or "").strip()
        if not text or len(text) > self.config["request_chars"]:
            raise ValueError("Enter a schedule request within the allowed length.")
        policy = {key: self.config[key] for key in ("tasks", "interval_minutes", "timezone")}
        prompt = self.config["prompt"] + "\n" + json.dumps({"policy": policy, "request": text}, ensure_ascii=False)
        client = LLMClient(self.repo)
        try:
            reply = client.complete(
                prompt,
                model_id=model_id,
                purpose="Scheduler draft",
                max_output_tokens=self.config["max_output_tokens"],
                max_output_chars=self.config["output_chars"],
                timeout_seconds=self.config["timeout_seconds"],
            )
        finally:
            client.session.close()
        try:
            body = loads(reply["text"])
            if isinstance(body, dict) and set(body) == {"clarification"} and isinstance(body["clarification"], str):
                return {"clarification": body["clarification"][: self.config["request_chars"]]}
            draft = ScheduleDraft.model_validate(body)
            cron = schedule_cron(draft)
        except (ValidationError, ValueError, TypeError) as exc:
            raise ValueError("The model did not return a valid schedule. Specify a task and recurrence.") from exc
        if draft.job_type not in self.config["tasks"]:
            raise ValueError("This task type is unavailable in AI scheduling.")
        current_binding, revision = (binding["id"], binding["revision"]) if binding else (None, None)
        identifier = uuid4().hex
        self.repo.db.execute(
            "INSERT INTO schedule_drafts(id,payload,binding_id,binding_revision,expires_at) VALUES(?,?,?,?,?)",
            (
                identifier,
                draft.model_dump_json(),
                current_binding,
                revision,
                time.time() + self.config["draft_lifetime_seconds"],
            ),
        )
        return self._public(identifier, draft, cron)

    def _read(self, identifier):
        if not re.fullmatch(r"[a-f0-9]{32}", str(identifier or "")):
            raise ValueError("Invalid schedule draft ID.")
        row = self.repo.db.query_one("SELECT * FROM schedule_drafts WHERE id=?", (identifier,))
        if row is None or row["expires_at"] <= time.time():
            raise ValueError("The schedule draft is missing or expired.")
        if row["binding_id"]:
            binding = self.repo.db.query_one("SELECT * FROM channel_bindings WHERE id=?", (row["binding_id"],))
            if (
                not binding
                or not binding["approved"]
                or binding["revision"] != row["binding_revision"]
                or "plan_job" not in json.loads(binding["permissions"])
            ):
                raise PermissionError("Channel permission changed. Request a new draft.")
        draft = ScheduleDraft.model_validate_json(row["payload"])
        if draft.job_type not in self.config["tasks"]:
            raise PermissionError("The task type is no longer allowed.")
        return row, draft, schedule_cron(draft)

    def _public(self, identifier, draft, cron):
        return {
            "draft_id": identifier,
            **draft.model_dump(),
            "timezone": self.config["timezone"],
            "cron_utc": cron,
            "next_run_utc": next_run_iso(cron),
            "enabled": False,
        }

    def review(self, identifier):
        row, draft, cron = self._read(identifier)
        return {**self._public(identifier, draft, cron), "job_id": row["job_id"]}

    def save(self, identifier):
        with self.repo.db.transaction(immediate=True):
            row, draft, cron = self._read(identifier)
            if row["job_id"] is not None:
                return row["job_id"]
            result = SchedulerService(self.repo).create(
                {"name": draft.name, "job_type": draft.job_type, "cron": cron, "enabled": False},
                reload_runtime=False,
            )
            identifier_job = int(result["job_id"])
            self.repo.db.execute("UPDATE schedule_drafts SET job_id=? WHERE id=?", (identifier_job, identifier))
        _reload_runtime_jobs()
        return identifier_job
