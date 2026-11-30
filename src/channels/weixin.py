"""Text-only Tencent iLink polling with bounded, persisted conversation context."""

import base64
import secrets
import threading
import time

from .config import credentials
from .contracts import DeliveryError, Inbound
from .store import digest
from .transport import ThreadTransport, checked_json


class WeixinTransport(ThreadTransport):
    def __init__(self, store, callback, client=None):
        super().__init__("weixin", store, callback, client)
        self.context_lock = threading.RLock()

    def _headers(self):
        token = credentials(self.name, self.cfg)["token"]
        if not token:
            raise DeliveryError("authorization")
        return {
            "Authorization": "Bearer " + token,
            "AuthorizationType": "ilink_bot_token",
            "X-WECHAT-UIN": base64.b64encode(str(secrets.randbits(32)).encode()).decode(),
            "Content-Type": "application/json",
        }

    def _call(self, endpoint, payload, **kwargs):
        data = checked_json(
            self.client,
            "POST",
            self.policy["api_url"] + "/ilink/bot/" + endpoint,
            headers=self._headers(),
            json={**payload, "base_info": {"channel_version": self.policy["version"]}},
            **kwargs,
        )
        if data.get("ret", 0) != 0 or data.get("errcode", 0) != 0:
            code = data.get("errcode") or data.get("ret")
            if code == -14:
                raise DeliveryError("authorization")
            if code in {-2, -3}:
                raise DeliveryError("context_required", retryable=True)
            raise DeliveryError("provider_rejected")
        return data

    def poll(self):
        cursor = self.store.state("weixin:cursor") or ""
        data = self._call(
            "getupdates",
            {"get_updates_buf": cursor},
            timeout=self.cfg["runtime"]["poll_seconds"] + self.cfg["runtime"]["api_timeout_seconds"],
        )
        for raw in data.get("msgs", []):
            self.receive(raw)
        self.store.state("weixin:cursor", data.get("get_updates_buf", cursor))
        self.status("online")
        self.stop.wait(self.cfg["runtime"]["tick_seconds"])

    def receive(self, raw):
        sender = str(raw.get("from_user_id") or "")
        if not sender or raw.get("message_type") != 1:
            return
        token = raw.get("context_token")
        if token:
            with self.context_lock:
                self.store.state("weixin:context:" + digest(sender), {"token": token, "stamp": time.time(), "used": 0})
                self.store.db.execute(
                    "UPDATE channel_outbox SET due=? WHERE status='pending' AND binding_id IN "
                    "(SELECT id FROM channel_bindings WHERE channel='weixin' AND sender=?)",
                    (time.time(), sender),
                )
        text = "\n".join(
            str(item.get("text_item", {}).get("text", "")) for item in raw.get("item_list", []) if item.get("type") == 1
        )
        identifier = str(raw.get("message_id") or raw.get("client_id") or "")
        self.callback(Inbound(self.name, identifier, sender, sender, text))

    def send(self, binding, text, delivery_id):
        with self.context_lock:
            key = "weixin:context:" + digest(binding["sender"])
            context = self.store.state(key)
            if (
                not context
                or time.time() - context["stamp"] > self.policy["context_seconds"]
                or context["used"] >= self.policy["context_budget"]
            ):
                raise DeliveryError("context_required", retryable=True)
            self._call(
                "sendmessage",
                {
                    "msg": {
                        "from_user_id": "",
                        "to_user_id": binding["conversation"],
                        "client_id": delivery_id,
                        "message_type": 2,
                        "message_state": 2,
                        "context_token": context["token"],
                        "item_list": [{"type": 1, "text_item": {"text": text}}],
                    }
                },
            )
            context["used"] += 1
            self.store.state(key, context)
