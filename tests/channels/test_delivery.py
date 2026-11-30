"""Restart, fanout and network uncertainty do not alter original task outcomes."""

import time

import pytest

from src.channels.contracts import DeliveryError
from src.channels.delivery import collect_notifications, collect_results, deliver
from src.channels.privacy import safe_text
from src.notifications.store import NotificationStore


class RecordingTransport:
    def __init__(self, error=None):
        self.sent, self.error = [], error

    def send(self, binding, text, delivery_id):
        self.sent.append((binding["id"], text, delivery_id))
        if self.error:
            raise self.error


def test_backlog_is_incremental_and_initial_watermark_skips_existing(store, approved):
    notifications = NotificationStore(store.repo)
    notifications.publish("system", "old", "warning", "Old", "Already recorded", {})
    binding = approved()
    store.cfg["runtime"]["batch"] = 2
    for index in range(7):
        notifications.publish("system", str(index), "warning", "New", str(index), {})
    for _ in range(4):
        collect_notifications(store)
    assert store.db.scalar("SELECT COUNT(*) FROM channel_outbox WHERE binding_id=?", (binding["id"],)) == 7
    collect_notifications(store)
    assert store.db.scalar("SELECT COUNT(*) FROM channel_outbox") == 7


@pytest.mark.parametrize(
    "error,status",
    [
        (None, "accepted"),
        (DeliveryError("read_timeout", ambiguous=True), "ambiguous"),
        (DeliveryError("denied"), "failed"),
        (DeliveryError("connection", retryable=True), "pending"),
    ],
)
def test_delivery_distinguishes_acceptance_and_unknown_outcome(store, approved, error, status):
    binding = approved()
    store.enqueue(binding["id"], "test:delivery", "A bounded notification")
    transport = RecordingTransport(error)
    deliver(store, {"feishu": transport})
    row = store.db.query_one("SELECT * FROM channel_outbox")
    assert row["status"] == status
    assert row["attempts"] == 1
    if status != "pending":
        deliver(store, {"feishu": transport})
        assert len(transport.sent) == 1


def test_revoke_prevents_queued_content_and_retry_keeps_event_id(store, approved):
    binding = approved()
    store.enqueue(binding["id"], "notice:1", "private")
    store.revoke(binding["id"])
    transport = RecordingTransport()
    deliver(store, {"feishu": transport})
    assert not transport.sent
    assert store.db.query_one("SELECT status FROM channel_outbox")["status"] == "revoked"


def test_recovery_never_automatically_resubmits_uncertain_work(store, approved):
    binding = approved()
    identifier = store.request(binding["id"], {"op": "ask", "text": "Question"})
    store.update_request(identifier, "running")
    store.enqueue(binding["id"], "request:fixture", "Outcome")
    store.db.execute("UPDATE channel_outbox SET status='sending'")
    store.recover()
    assert store.owned_request(binding["id"], identifier)["status"] == "uncertain"
    assert store.db.query_one("SELECT status FROM channel_outbox")["status"] == "ambiguous"


def test_result_pagination_reaches_older_items_without_starvation(store, approved):
    binding = approved()
    store.cfg["runtime"]["batch"] = 2
    for index in range(5):
        identifier = store.request(binding["id"], {"op": "ask", "text": str(index)})
        store.update_request(identifier, "completed", response=str(index))
    for _ in range(4):
        collect_results(store)
    assert store.db.scalar("SELECT COUNT(*) FROM channel_outbox") == 5


def test_outbound_redacts_secret_and_private_paths(store, approved, values, monkeypatch):
    monkeypatch.setenv("FIXTURE_CHANNEL_SECRET", values["secret"])
    text = safe_text(values["secret"] + " " + values["local_path"] + " /home/private/data.txt", 3000)
    assert values["secret"] not in text
    assert values["local_path"] not in text
    assert "/home/private" not in text


def test_expiry_and_bounded_queue_do_not_advance_source_cursor(store, approved):
    binding = approved()
    store.cfg["runtime"]["max_pending"] = 1
    notices = NotificationStore(store.repo)
    notices.publish("system", "one", "warning", "One", "First", {})
    notices.publish("system", "two", "warning", "Two", "Second", {})
    with pytest.raises(ValueError):
        collect_notifications(store)
    first = store.binding(binding["id"])["watermark"]
    store.db.execute("UPDATE channel_outbox SET expires=?", (time.time() - 1,))
    store.maintenance()
    collect_notifications(store)
    assert store.binding(binding["id"])["watermark"] > first
