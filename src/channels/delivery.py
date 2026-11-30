"""Durable destination-specific notification fanout and conservative send retry."""

import json
import secrets
import time

from .contracts import DeliveryError


def collect_notifications(store):
    for binding in store.db.query("SELECT * FROM channel_bindings WHERE approved=1"):
        if "push" not in json.loads(binding["permissions"]):
            continue
        rows = store.db.query(
            "SELECT * FROM notifications WHERE id>? ORDER BY id LIMIT ?",
            (binding["watermark"], store.cfg["runtime"]["batch"]),
        )
        for event in rows:
            with store.db.transaction():
                active = store.binding(binding["id"])
                if not active["approved"]:
                    break
                if (
                    event["source"] in json.loads(active["sources"])
                    and event["severity"] in json.loads(active["severities"])
                    and not event["resolved_at"]
                ):
                    store.enqueue(binding["id"], "notice:" + str(event["id"]), event["title"] + "\n" + event["message"])
                store.db.execute("UPDATE channel_bindings SET watermark=? WHERE id=?", (event["id"], binding["id"]))


def collect_results(store):
    rows = store.db.query(
        "SELECT r.* FROM channel_requests r LEFT JOIN channel_outbox o "
        "ON o.binding_id=r.binding_id AND o.event_key='request:'||r.id "
        "WHERE r.status IN ('completed','failed','cancelled','uncertain','partial') AND o.id IS NULL "
        "ORDER BY r.updated LIMIT ?",
        (store.cfg["runtime"]["batch"],),
    )
    for row in rows:
        binding = store.binding(row["binding_id"])
        if binding["approved"]:
            store.enqueue(binding["id"], "request:" + row["id"], f"{row['id']} | {row['status']}\n{row['response']}")


def deliver(store, adapters, owned=lambda: True):
    now = time.time()
    rows = store.db.query(
        "SELECT * FROM channel_outbox WHERE status='pending' AND due<=? ORDER BY created LIMIT ?",
        (now, store.cfg["runtime"]["batch"]),
    )
    sent = set()
    for row in rows:
        if not owned():
            return
        binding = store.binding(row["binding_id"])
        pair = row["event_key"].startswith("pair:")
        allowed = (binding["approved"] or pair and binding["expires"] > now) and binding["revision"] == row[
            "grant_revision"
        ]
        if row["event_key"].startswith("notice:"):
            allowed = allowed and "push" in json.loads(binding["permissions"])
        status = "revoked" if not allowed else "expired" if row["expires"] <= now else None
        adapter = adapters.get(binding["channel"])
        if binding["channel"] in sent:
            continue
        if status:
            store.db.execute("UPDATE channel_outbox SET status=?,updated=? WHERE id=?", (status, now, row["id"]))
            continue
        if not adapter:
            continue
        sent.add(binding["channel"])
        with store.db.transaction():
            claimed = store.db.execute(
                "UPDATE channel_outbox SET status='sending',attempts=attempts+1,updated=? WHERE id=? AND status='pending'",
                (now, row["id"]),
            )
            if not claimed.rowcount:
                continue
        try:
            adapter.send(binding, row["text"], row["id"])
            status, due = "accepted", now
            previous = store.state("health:" + binding["channel"]) or {}
            store.state("health:" + binding["channel"], {**previous, "last_send_accepted": time.time()})
        except Exception as exc:
            failure = exc if isinstance(exc, DeliveryError) else DeliveryError(type(exc).__name__, ambiguous=True)
            context = failure.category == "context_required"
            retry = (
                failure.retryable
                and not failure.ambiguous
                and (context or row["attempts"] + 1 < store.cfg["runtime"]["max_attempts"])
            )
            status = "pending" if retry else "ambiguous" if failure.ambiguous else "failed"
            due = now + min(
                store.cfg["runtime"]["retry_seconds"] * 2 ** min(row["attempts"], store.cfg["runtime"]["max_attempts"]),
                store.cfg["runtime"]["retry_max_seconds"],
            ) * secrets.SystemRandom().uniform(0.8, 1.2)
            previous = store.state("health:" + binding["channel"]) or {}
            store.state(
                "health:" + binding["channel"],
                {**previous, "delivery_error": failure.category},
            )
        store.db.execute(
            "UPDATE channel_outbox SET status=?,due=?,updated=? WHERE id=?", (status, due, time.time(), row["id"])
        )
        if not owned():
            return
