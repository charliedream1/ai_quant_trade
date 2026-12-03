"""The model drafts scheduler inputs and explicit approval is idempotent."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest

from src.agent.llm_client import LLMClient
from src.core.repository import Repository
from src.scheduler import cron
from src.scheduler.assistant import ScheduleAssistant

DRAFT = '{"name":"Collect news","job_type":"news_fetch","cadence":"weekdays","hour":7,"minute":30,"weekday":null,"interval_minutes":null}'


def test_preview_and_save_create_one_disabled_job(client, monkeypatch):
    monkeypatch.setattr(LLMClient, "complete", lambda *args, **kwargs: {"text": DRAFT})
    service = ScheduleAssistant()
    draft = service.generate("Collect news weekdays at 07:30 Shanghai time")
    assert draft["cron_utc"] == "30 23 * * sun,mon,tue,wed,thu"
    starting_at = datetime(2026, 12, 4, 0, 0, tzinfo=timezone.utc)
    expected = "2026-12-06T23:30:00Z"
    assert cron.next_run_iso(draft["cron_utc"], starting_at) == expected
    monkeypatch.setattr(cron, "CronTrigger", None)
    assert cron.next_run_iso(draft["cron_utc"], starting_at) == expected
    repo = Repository()
    assert repo.db.scalar("SELECT COUNT(*) FROM scheduled_jobs") == 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(service.save, [draft["draft_id"]] * 2)
    assert first == second
    assert repo.db.scalar("SELECT COUNT(*) FROM scheduled_jobs") == 1
    job = repo.get("scheduled_jobs", first)
    assert job["enabled"] == 0
    assert job["next_run_at"] is None
    response = client.delete(f"/api/v1/jobs/{first}").json()
    assert response["code"] != 0
    assert repo.get("scheduled_jobs", first)["id"] == first


@pytest.mark.parametrize(
    "text",
    [
        DRAFT.replace("news_fetch", "data_maintain"),
        DRAFT[:-1] + ',"delete":true}',
        DRAFT.replace('"hour":7', '"hour":"7"'),
    ],
)
def test_model_cannot_inject_unsupported_job_or_fields(client, monkeypatch, text):
    monkeypatch.setattr(LLMClient, "complete", lambda *args, **kwargs: {"text": text})
    with pytest.raises(ValueError):
        ScheduleAssistant().generate("Schedule a task")
    assert Repository().db.scalar("SELECT COUNT(*) FROM schedule_drafts") == 0
