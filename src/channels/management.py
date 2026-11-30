"""Administrator operations expose safe readiness and exact binding grants."""

import importlib.util
import time
from uuid import uuid4

from src.core.env_file import save_env_value
from src.core.task_control import lease_alive

from .config import credentials
from .runtime import start_gateway, stop_gateway
from .store import ChannelStore
from .weixin_login import WeixinLogin


class ChannelManagement:
    def __init__(self, store=None):
        self.store = store or ChannelStore()

    def snapshot(self):
        store = self.store
        active = lease_alive("messaging", "gateway", store.repo)
        channels = []
        for name, policy in store.cfg["channels"].items():
            row = store.db.query_one("SELECT enabled FROM channel_options WHERE channel=?", (name,))
            health = store.state("health:" + name) or {}
            channels.append(
                {
                    "channel": name,
                    "enabled": bool(row["enabled"]) if row else policy["enabled"],
                    "configured": all(credentials(name, store.cfg).values()),
                    "dependency_ready": importlib.util.find_spec(
                        {"feishu": "lark_oapi", "wecom": "websocket", "weixin": "httpx"}[name]
                    )
                    is not None,
                    "health": health if active else {"status": "stopped"},
                }
            )
        return {
            "enabled": store.cfg["enabled"],
            "gateway_active": active,
            "channels": channels,
            "bindings": [
                store.public_binding(row)
                for row in store.db.query(
                    "SELECT * FROM channel_bindings ORDER BY created DESC LIMIT ?",
                    (store.cfg["runtime"]["max_pending"],),
                )
            ],
            "deliveries": store.db.query("SELECT status,COUNT(*) AS count FROM channel_outbox GROUP BY status"),
            "oldest_pending_seconds": max(
                0,
                time.time()
                - (store.db.scalar("SELECT MIN(created) FROM channel_outbox WHERE status='pending'") or time.time()),
            ),
            "requests": store.db.query(
                "SELECT id,binding_id,status,kind,task_id,updated FROM channel_requests ORDER BY created DESC LIMIT ?",
                (store.cfg["runtime"]["batch"],),
            ),
            "error_type": store.state("gateway:error") or "",
        }

    def gateway(self, enabled):
        save_env_value(self.store.cfg["enabled_env"], "true" if enabled else "false")
        if enabled:
            start_gateway()
        else:
            stop_gateway()
        return {"enabled": enabled}

    def channel(self, name, enabled):
        if name not in self.store.cfg["channels"]:
            raise ValueError("Unknown channel")
        self.store.db.execute(
            "INSERT INTO channel_options(channel,enabled) VALUES(?,?) ON CONFLICT(channel) DO UPDATE SET enabled=excluded.enabled",
            (name, int(enabled)),
        )
        return {"channel": name, "enabled": enabled}

    def test_message(self, identifier):
        binding = self.store.authorize(identifier, "push")
        self.store.enqueue(binding["id"], "test:" + uuid4().hex, self.store.cfg["ui"]["test_text"])
        return {"queued": True}

    def login(self, action):
        login = WeixinLogin(self.store)
        if action == "begin":
            return login.begin()
        if action == "poll":
            return login.poll()
        if action == "cancel":
            login.cancel()
            return {"status": "cancelled"}
        raise ValueError("Unknown login action")
