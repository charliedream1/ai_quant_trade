"""Official SDK receives in an isolated process; HTTP sends use provider idempotency."""

import json
import os
import subprocess  # nosec B404 - module names are fixed internal gateway workers.
import sys
import time

from src.core.config import PROJECT_ROOT, get_settings

from .config import credentials
from .contracts import DeliveryError, Inbound
from .transport import ThreadTransport, checked_json


def feishu_message(raw, bot_id=""):
    event = raw.get("event", {})
    message = event.get("message", {})
    if event.get("sender", {}).get("sender_type") != "user" or message.get("message_type") != "text":
        return None
    sender = event.get("sender", {}).get("sender_id", {}).get("open_id", "")
    content = json.loads(message.get("content") or "{}")
    mentions = message.get("mentions") or []
    text = str(content.get("text", ""))
    for mention in mentions:
        text = text.replace(mention.get("key", ""), "") if mention.get("key") else text
    return Inbound(
        "feishu",
        message.get("message_id", ""),
        sender,
        message.get("chat_id", ""),
        text.strip(),
        message.get("chat_type") == "group",
        bool(bot_id) and any(item.get("id", {}).get("open_id") == bot_id for item in mentions),
    )


def worker_environment():
    cfg = get_settings()
    return {
        **os.environ,
        "ALL_IN_ONE_DB_PATH": str(cfg.db_path),
        "ALL_IN_ONE_DATA_DIR": str(cfg.data_dir),
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def spawn_module(module, *args):
    return subprocess.Popen(  # nosec B603 - fixed module argv, project cwd and inherited local env only.
        [sys.executable, "-m", module, *args],
        cwd=PROJECT_ROOT,
        env=worker_environment(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


def stop_process(process, seconds):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=seconds)


class FeishuTransport(ThreadTransport):
    def __init__(self, store, callback, owner="", client=None):
        super().__init__("feishu", store, callback, client)
        self.owner, self.process = owner, None
        self.token, self.token_expiry = "", 0.0
        self.base_url = self.policy["api_urls"][self.policy["domain"]]

    def poll(self):
        if self.process is None or self.process.poll() is not None:
            self.status("connecting")
            self.process = spawn_module("src.channels.feishu_worker", self.owner)
        self.stop.wait(self.cfg["runtime"]["retry_seconds"])

    def access_token(self):
        if time.time() >= self.token_expiry:
            values = credentials("feishu", self.cfg)
            if not values["app_id"] or not values["app_secret"]:
                raise DeliveryError("authorization")
            data = checked_json(
                self.client,
                "POST",
                self.base_url + "/open-apis/auth/v3/tenant_access_token/internal",
                json={"app_id": values["app_id"], "app_secret": values["app_secret"]},
            )
            if data.get("code") != 0 or not data.get("tenant_access_token"):
                raise DeliveryError("authorization")
            self.token, self.token_expiry = data["tenant_access_token"], time.time() + float(data["expire"]) / 2
        return self.token

    def identity(self):
        data = checked_json(
            self.client,
            "GET",
            self.base_url + "/open-apis/bot/v3/info/",
            headers={"Authorization": "Bearer " + self.access_token()},
        )
        if data.get("code") != 0 or not data.get("bot", {}).get("open_id"):
            raise DeliveryError("bot_identity_unavailable")
        return data["bot"]["open_id"]

    def send(self, binding, text, delivery_id):
        data = checked_json(
            self.client,
            "POST",
            self.base_url + "/open-apis/im/v1/messages",
            params={"receive_id_type": "chat_id"},
            headers={"Authorization": "Bearer " + self.access_token()},
            json={
                "receive_id": binding["conversation"],
                "msg_type": "text",
                "content": json.dumps({"text": text}, ensure_ascii=False),
                "uuid": delivery_id,
            },
        )
        if data.get("code") != 0:
            if data.get("code") in {99991663, 99991668}:
                self.token_expiry = 0
            raise DeliveryError("provider_rejected")

    def close(self):
        super().close()
        if self.process:
            stop_process(self.process, self.cfg["runtime"]["shutdown_seconds"])
