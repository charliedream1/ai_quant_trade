"""Platform API, worker process, real scheduler service and lifecycle acceptance."""

import json
import statistics
import threading
import time
from uuid import uuid4

from src.agent.llm_client import LLMClient
from src.agent.rag import RAGService
from src.channels.actions import PlatformActions
from src.channels.commands import CommandRouter
from src.channels.delivery import collect_notifications, deliver
from src.channels.feishu import spawn_module
from src.channels.runtime import Gateway
from src.channels.store import ChannelStore
from src.channels.worker import execute_request
from src.core.task_control import TaskLease
from src.notifications.store import NotificationStore

from .test_delivery import RecordingTransport


def test_platform_routes_pair_grant_revoke_and_reject_forged_ingress(client, inbound, values):
    store = ChannelStore()
    message = inbound()
    code = store.pairing(message)
    binding = store.identify(message)
    response = client.post(
        f"/api/v1/channels/bindings/{binding['id']}/approve", json={"code": code, "permissions": ["query"]}
    )
    assert response.status_code == 200, response.text
    snapshot = client.get("/api/v1/channels").json()["data"]
    assert snapshot["bindings"][0]["approved"] == 1
    assert "code_hash" not in json.dumps(snapshot)
    assert client.post("/api/v1/channels/message", json={"text": "/run anything"}).status_code == 404
    assert (
        client.post(
            "/api/v1/channels/feishu/enabled", json={"enabled": True}, headers={"Origin": "https://example.com"}
        ).status_code
        == 403
    )
    assert CommandRouter(store).handle(inbound("/ask " + values["question"])) == store.cfg["messages"]["denied"]
    assert client.post(f"/api/v1/channels/bindings/{binding['id']}/revoke").status_code == 200
    assert store.binding(binding["id"])["approved"] == 0


def test_real_disposable_process_answers_and_records_completion(store, approved, values):
    binding = approved()
    identifier = store.request(binding["id"], {"op": "ask", "text": values["question"]})
    store.update_request(identifier, "running")
    process = spawn_module("src.channels.worker", identifier)
    try:
        assert process.wait(timeout=120) == 0
        row = store.owned_request(binding["id"], identifier)
        assert row["status"] == "completed", row
        assert row["response"]
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)


def test_model_history_isolated_by_binding_and_library(store, approved, values, monkeypatch):
    calls = []

    def complete(self, prompt, **kwargs):
        calls.append(kwargs)
        return {"text": values["answer"]}

    monkeypatch.setattr(LLMClient, "complete", complete)
    owner = approved()
    other = approved(sender=values["other_sender"])
    previous = store.request(owner["id"], {"op": "ask", "text": values["question"]})
    store.update_request(previous, "completed", response=values["answer"])
    actions = PlatformActions(store)
    actions._answer(owner, {"op": "ask", "text": values["question"]})
    actions._answer(other, {"op": "ask", "text": values["question"]})
    assert calls[0]["history"] and calls[1]["history"] == []
    scopes = []

    def ask(self, payload):
        scopes.append(payload)
        return {"answer": values["answer"], "references": []}

    monkeypatch.setattr(RAGService, "ask", ask)
    for binding in (owner, other):
        actions._answer(binding, {"op": "kb", "library": values["library"], "text": values["question"]})
    assert scopes[0]["session_id"] != scopes[1]["session_id"]
    assert all(item["library_name"] == values["library"] for item in scopes)


def test_standby_gateway_acquires_after_owner_closes(store, monkeypatch):
    existing = TaskLease("messaging", "gateway", store.repo)
    store.cfg["runtime"]["retry_seconds"] = 0.05
    acquired = threading.Event()
    gateway = Gateway(store)
    monkeypatch.setattr(gateway, "tick", acquired.set)
    gateway.start()
    try:
        assert not acquired.wait(0.1)
        existing.close()
        assert acquired.wait(5)
    finally:
        gateway.close()
        existing.close()
    assert not gateway.thread.is_alive()


def test_local_delivery_latency_and_publication_overhead(store, approved):
    approved()
    transport = RecordingTransport()
    notices = NotificationStore(store.repo)
    publication, end_to_end = [], []
    for _ in range(20):
        start = time.perf_counter()
        notices.publish("system", uuid4().hex, "warning", "Latency fixture", "Local protocol acceptance", {})
        published = time.perf_counter()
        collect_notifications(store)
        deliver(store, {"feishu": transport})
        end_to_end.append((time.perf_counter() - start) * 1000)
        publication.append((published - start) * 1000)
    assert len(transport.sent) == 20
    summary = {
        "samples": len(end_to_end),
        "publication_median_ms": statistics.median(publication),
        "local_p95_ms": sorted(end_to_end)[int(len(end_to_end) * 0.95) - 1],
    }
    store.state("acceptance:latency", summary)
    assert summary["local_p95_ms"] < 2000


def test_cancel_permission_stops_only_own_accepted_request(store, approved, values):
    binding = approved()
    identifier = store.request(binding["id"], {"op": "ask", "text": values["question"]})
    actions = PlatformActions(store)
    actions._cancel(binding, {"request_id": identifier})
    gateway = Gateway(store)
    gateway._workers()
    assert store.owned_request(binding["id"], identifier)["status"] == "cancelled"


def test_failed_domain_result_is_not_reported_as_success(store, approved, monkeypatch):
    binding = approved()
    identifier = store.request(binding["id"], {"op": "run", "name": "fixture"})
    store.update_request(identifier, "running")
    monkeypatch.setattr(PlatformActions, "execute", lambda *_: json.dumps({"status": "failed"}))
    execute_request(store, identifier)
    assert store.owned_request(binding["id"], identifier)["status"] == "failed"
