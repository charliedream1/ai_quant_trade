"""Persistent identities, one-time grants, request records and independent delivery state."""

import json
import secrets
import time
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from src.core.repository import Repository
from src.notifications.store import NotificationStore

from .config import channel_config
from .privacy import safe_text


def digest(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class ChannelStore:
    def __init__(self, repo=None, cfg=None):
        self.repo = repo or Repository()
        self.db = self.repo.db
        self.cfg = cfg or channel_config()
        NotificationStore(self.repo)
        self.db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))

    def state(self, key: str, value=None):
        if value is not None:
            self.db.execute(
                "INSERT INTO channel_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value, ensure_ascii=False)),
            )
        row = self.db.query_one("SELECT value FROM channel_state WHERE key=?", (key,))
        return json.loads(row["value"]) if row else None

    def binding(self, identifier):
        row = self.db.query_one("SELECT * FROM channel_bindings WHERE id=?", (identifier,))
        if not row:
            raise ValueError("Unknown binding")
        return row

    def identify(self, message):
        return self.db.query_one(
            "SELECT * FROM channel_bindings WHERE channel=? AND sender=? AND conversation=?",
            (message.channel, message.sender, message.conversation),
        )

    def pairing(self, message):
        now = time.time()
        with self.db.transaction():
            row = self.identify(message)
            if row and (row["approved"] or row["expires"] > now):
                return None
            if (
                not row
                and self.db.scalar("SELECT COUNT(*) FROM channel_bindings WHERE approved=0 AND expires>?", (now,))
                >= self.cfg["runtime"]["max_pending"]
            ):
                return None
            code = secrets.token_hex(4).upper()
            self.db.execute(
                "INSERT INTO channel_bindings(id,channel,sender,conversation,code_hash,expires,created) "
                "VALUES(?,?,?,?,?,?,?) ON CONFLICT(channel,sender,conversation) DO UPDATE SET "
                "code_hash=excluded.code_hash,expires=excluded.expires,attempts=0",
                (
                    uuid4().hex,
                    message.channel,
                    message.sender,
                    message.conversation,
                    digest(code),
                    now + self.cfg["runtime"]["pairing_seconds"],
                    now,
                ),
            )
            return code

    def grant(self, identifier, code: str, grants: dict):
        if any(not str(value).strip() or len(value) > 128 for field in grants.values() for value in field):
            raise ValueError("Grant names must be nonempty and bounded")
        for field, allowed in (("permissions", "permissions"), ("sources", "sources"), ("severities", "severities")):
            if set(grants.get(field, [])) - set(self.cfg[allowed]):
                raise ValueError("Unknown grant or subscription")
        if set(grants.get("templates", [])) - set(self.cfg["templates"]):
            raise ValueError("Unknown template")
        with self.db.transaction():
            row = self.binding(identifier)
            if not row["approved"]:
                valid = row["expires"] > time.time() and row["attempts"] < self.cfg["runtime"]["max_pair_attempts"]
                if not valid or not secrets.compare_digest(row["code_hash"], digest(code.strip().upper())):
                    # Commit the attempt even though validation fails outside this transaction.
                    self.db.execute("UPDATE channel_bindings SET attempts=attempts+1 WHERE id=?", (identifier,))
                    valid = False
                if not valid:
                    result = None
                else:
                    result = row
            else:
                result = row
            if result:
                watermark = self.db.scalar("SELECT COALESCE(MAX(id),0) FROM notifications") or 0
                self.db.execute(
                    "UPDATE channel_bindings SET approved=1,permissions=?,sources=?,severities=?,libraries=?,templates=?,"
                    "revision=revision+1,watermark=? WHERE id=?",
                    (
                        *(
                            json.dumps(grants.get(field, []), ensure_ascii=False)
                            for field in ("permissions", "sources", "severities", "libraries", "templates")
                        ),
                        watermark,
                        identifier,
                    ),
                )
        if not result:
            raise ValueError("Pairing code invalid or expired")
        return self.public_binding(self.binding(identifier))

    def revoke(self, identifier):
        self.binding(identifier)
        self.db.execute(
            "UPDATE channel_bindings SET approved=0,revision=revision+1,expires=0 WHERE id=?", (identifier,)
        )

    @staticmethod
    def public_binding(row):
        return {
            key: json.loads(row[key])
            if key in {"permissions", "sources", "severities", "libraries", "templates"}
            else row[key]
            for key in (
                "id",
                "channel",
                "sender",
                "conversation",
                "approved",
                "expires",
                "permissions",
                "sources",
                "severities",
                "libraries",
                "templates",
                "revision",
            )
        }

    def authorize(self, identifier, permission):
        row = self.binding(identifier)
        if not row["approved"] or permission not in json.loads(row["permissions"]):
            raise PermissionError("Binding does not permit this operation")
        return row

    def consume_inbound(self, message):
        identifier = digest([message.sender, message.conversation, message.message_id])
        with self.db.transaction():
            count = self.db.scalar(
                "SELECT COUNT(*) FROM channel_inbound WHERE channel=? AND created>?",
                (message.channel, time.time() - self.cfg["runtime"]["inbound_window_seconds"]),
            )
            if count >= self.cfg["runtime"]["inbound_per_window"]:
                return False
            cursor = self.db.execute(
                "INSERT OR IGNORE INTO channel_inbound(channel,message_id,created) VALUES(?,?,?)",
                (message.channel, identifier, time.time()),
            )
            return cursor.rowcount == 1

    def preview(self, row, action):
        code = secrets.token_hex(5).upper()
        self.db.execute(
            "INSERT INTO channel_confirmations(code_hash,binding_id,revision,action,expires) VALUES(?,?,?,?,?)",
            (
                digest(code),
                row["id"],
                row["revision"],
                json.dumps(action, sort_keys=True),
                time.time() + self.cfg["runtime"]["confirmation_seconds"],
            ),
        )
        return code

    def confirm(self, identifier, code):
        with self.db.transaction():
            row = self.binding(identifier)
            record = self.db.query_one("SELECT * FROM channel_confirmations WHERE code_hash=?", (digest(code.upper()),))
            if (
                not record
                or not row["approved"]
                or record["binding_id"] != identifier
                or record["revision"] != row["revision"]
                or record["consumed"]
                or record["expires"] <= time.time()
            ):
                raise PermissionError("Confirmation invalid or expired")
            self.db.execute("UPDATE channel_confirmations SET consumed=1 WHERE code_hash=?", (record["code_hash"],))
            return json.loads(record["action"])

    def request(self, identifier, action):
        now, request_id = time.time(), uuid4().hex
        self.db.execute(
            "INSERT INTO channel_requests(id,binding_id,grant_revision,action,status,created,updated) VALUES(?,?,?,?,'accepted',?,?)",
            (request_id, identifier, self.binding(identifier)["revision"], json.dumps(action), now, now),
        )
        return request_id

    def update_request(self, identifier, status, *, kind="", task_id="", response=""):
        self.db.execute(
            "UPDATE channel_requests SET status=?,kind=?,task_id=?,response=?,updated=? WHERE id=?",
            (
                status,
                kind,
                str(task_id),
                safe_text(response, self.cfg["runtime"]["output_chars"]),
                time.time(),
                identifier,
            ),
        )

    def owned_request(self, binding_id, request_id):
        row = self.db.query_one("SELECT * FROM channel_requests WHERE id=? AND binding_id=?", (request_id, binding_id))
        if not row:
            raise PermissionError("Request does not belong to this binding")
        return row

    def enqueue(self, identifier, event_key, text):
        now = time.time()
        if self.db.scalar(
            "SELECT COUNT(*) FROM channel_outbox WHERE binding_id=? AND event_key=?", (identifier, event_key)
        ):
            return
        queued = self.db.scalar("SELECT COUNT(*) FROM channel_outbox WHERE status IN ('pending','sending')")
        if queued >= self.cfg["runtime"]["max_pending"]:
            raise ValueError("Delivery queue full")
        self.db.execute(
            "INSERT OR IGNORE INTO channel_outbox(id,binding_id,grant_revision,event_key,text,due,expires,created,updated) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (
                uuid4().hex,
                identifier,
                self.binding(identifier)["revision"],
                event_key,
                safe_text(text, self.cfg["runtime"]["output_chars"]),
                now,
                now + self.cfg["runtime"]["retention_seconds"],
                now,
                now,
            ),
        )

    def recover(self):
        self.db.execute("UPDATE channel_requests SET status='uncertain' WHERE status='running'")
        self.db.execute("UPDATE channel_outbox SET status='ambiguous' WHERE status='sending'")

    def maintenance(self):
        now = time.time()
        cutoff = now - self.cfg["runtime"]["retention_seconds"]
        self.db.execute(
            "UPDATE channel_outbox SET status='expired',text='' WHERE status='pending' AND expires<=?", (now,)
        )
        # Keep hashed provider IDs as replay tombstones after message bodies expire.
        self.db.execute("DELETE FROM channel_confirmations WHERE expires<?", (cutoff,))
        self.db.execute(
            "UPDATE channel_requests SET response='',action='{}' WHERE updated<? AND status NOT IN ('accepted','running')",
            (cutoff,),
        )
        self.db.execute(
            "UPDATE channel_outbox SET text='' WHERE updated<? AND status NOT IN ('pending','sending')", (cutoff,)
        )
