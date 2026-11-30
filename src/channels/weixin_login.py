"""Administrator-driven QR login; account tokens are saved only to the local env file."""

import time
from urllib.parse import urlsplit

import httpx

from src.core.env_file import save_env_value

from .transport import checked_json


class WeixinLogin:
    def __init__(self, store, client=None):
        self.store = store
        self.policy = store.cfg["channels"]["weixin"]
        self.client = client

    def call(self, url, params):
        if self.client:
            return checked_json(self.client, "GET", url, params=params)
        with httpx.Client(timeout=self.store.cfg["runtime"]["api_timeout_seconds"], trust_env=False) as client:
            return checked_json(client, "GET", url, params=params)

    def begin(self):
        result = self.call(self.policy["api_url"] + "/ilink/bot/get_bot_qrcode", {"bot_type": 3})
        if not result.get("qrcode") or not result.get("qrcode_img_content"):
            raise ValueError("QR login not available")
        state = {
            "qrcode": result["qrcode"],
            "url": result["qrcode_img_content"],
            "expires": time.time() + self.policy["qr_seconds"],
            "base_url": self.policy["api_url"],
            "status": "wait",
        }
        self.store.state("weixin:login", state)
        return {key: state[key] for key in ("url", "expires", "status")}

    def poll(self):
        state = self.store.state("weixin:login")
        if not state or state["expires"] <= time.time() or state["status"] == "cancelled":
            return {"status": "expired"}
        if state["status"] == "confirmed":
            return {"status": "confirmed"}
        result = self.call(state["base_url"] + "/ilink/bot/get_qrcode_status", {"qrcode": state["qrcode"]})
        status = result.get("status", "wait")
        if status == "scaned" and result.get("scaned_redirect_uri"):
            redirect = urlsplit(result["scaned_redirect_uri"])
            if (
                redirect.scheme != "https"
                or redirect.username
                or redirect.password
                or redirect.port not in {None, 443}
                or not (redirect.hostname or "").endswith(".weixin.qq.com")
            ):
                raise ValueError("QR redirect host not allowed")
            state["base_url"] = "https://" + redirect.netloc
        if status == "confirmed":
            token, bot = result.get("bot_token"), result.get("ilink_bot_id")
            if not token or not bot:
                raise ValueError("QR confirmation missing credentials")
            save_env_value(self.policy["token_env"], token)
            save_env_value(self.policy["bot_id_env"], bot)
            self.store.state("weixin:cursor", "")
        state["status"] = status
        self.store.state("weixin:login", state)
        return {"status": status}

    def cancel(self):
        self.store.state("weixin:login", {"status": "cancelled", "expires": 0})
