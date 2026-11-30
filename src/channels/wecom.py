"""Text-only WeCom AI Bot protocol with authenticated connection and explicit send ACKs."""

import importlib
import json
import threading
import time
from uuid import uuid4

from .config import credentials
from .contracts import DeliveryError, Inbound
from .transport import ThreadTransport


class WecomTransport(ThreadTransport):
    def __init__(self, store, callback, client=None):
        super().__init__("wecom", store, callback, client)
        self.socket = None
        self.authenticated = False
        self.lock = threading.RLock()
        self.pending: dict = {}
        self.auth_id, self.ping_id = "", ""
        self.last_ping, self.last_ack = 0.0, time.monotonic()

    def frame(self, command, body, identifier=None):
        identifier = identifier or uuid4().hex
        if self.socket is None:
            raise DeliveryError("connection", retryable=True)
        self.socket.send(
            json.dumps({"cmd": command, "headers": {"req_id": identifier}, "body": body}, ensure_ascii=False)
        )
        return identifier

    def poll(self):
        ws = importlib.import_module("websocket")
        try:
            if self.socket is None:
                values = credentials(self.name, self.cfg)
                if not values["bot_id"] or not values["secret"]:
                    raise DeliveryError("authorization")
                self.socket = ws.create_connection(
                    self.policy["websocket_url"], timeout=self.cfg["runtime"]["tick_seconds"], http_no_proxy=["*"]
                )
                self.auth_id = uuid4().hex
                self.frame("aibot_subscribe", {"bot_id": values["bot_id"], "secret": values["secret"]}, self.auth_id)
                self.last_ping = self.last_ack = time.monotonic()
            now = time.monotonic()
            if now - self.last_ack > self.policy["heartbeat_seconds"] * 2:
                raise DeliveryError("heartbeat_missing", retryable=True)
            if self.authenticated and now - self.last_ping >= self.policy["heartbeat_seconds"]:
                self.ping_id = self.frame("ping", {})
                self.last_ping = now
            raw = self.socket.recv()
            if not raw:
                raise DeliveryError("connection", retryable=True)
            if len(raw) > self.cfg["runtime"]["max_message_chars"] * 4:
                raise ValueError("Incoming frame too large")
            self.receive(json.loads(raw))
        except ws.WebSocketTimeoutException:
            return
        except Exception:
            self.authenticated = False
            if self.socket:
                self.socket.close()
            self.socket = None
            raise

    def receive(self, frame):
        identifier = frame.get("headers", {}).get("req_id", "")
        if identifier in {self.auth_id, self.ping_id} and identifier:
            if frame.get("errcode") != 0:
                raise DeliveryError("authorization")
            self.authenticated = True
            self.last_ack = time.monotonic()
            self.status("online")
            return
        with self.lock:
            if identifier in self.pending:
                event, result = self.pending[identifier]
                result.update(frame)
                event.set()
                return
        if not self.authenticated or frame.get("cmd") != "aibot_msg_callback":
            return
        body = frame.get("body", {})
        if body.get("msgtype") != "text":
            return
        sender = body.get("from", {}).get("userid", "")
        # Group callbacks are not accepted without a verified provider mention flag.
        self.callback(
            Inbound(
                self.name,
                body.get("msgid", ""),
                sender,
                body.get("chatid") or sender,
                body.get("text", {}).get("content", ""),
                body.get("chattype") == "group",
                body.get("at_bot") is True,
            )
        )

    def send(self, binding, text, delivery_id):
        if not self.authenticated:
            raise DeliveryError("connection", retryable=True)
        event = threading.Event()
        result: dict = {}
        with self.lock:
            self.pending[delivery_id] = event, result
        try:
            try:
                self.frame(
                    "aibot_send_msg",
                    {"chatid": binding["conversation"], "msgtype": "markdown", "markdown": {"content": text}},
                    delivery_id,
                )
            except Exception:
                raise DeliveryError("transport_outcome_unknown", ambiguous=True) from None
            if not event.wait(self.cfg["runtime"]["api_timeout_seconds"]):
                raise DeliveryError("ack_missing", ambiguous=True)
            if result.get("errcode") != 0:
                raise DeliveryError("provider_rejected")
        finally:
            with self.lock:
                self.pending.pop(delivery_id, None)

    def close(self):
        self.stop.set()
        if self.socket:
            self.socket.close()
        super().close()
