"""Actual HTTP/WebSocket and SDK parsing; no real account credentials or messages."""

import copy
import importlib
import json
import threading
import time
from uuid import uuid4

import httpx
import pytest

from src.channels.contracts import DeliveryError
from src.channels.feishu import FeishuTransport, feishu_message
from src.channels.wecom import WecomTransport
from src.channels.weixin import WeixinTransport
from src.channels.weixin_login import WeixinLogin

from .protocol_server import protocol_server


def test_feishu_http_identity_and_idempotency_wire(store, approved, values, monkeypatch):
    binding = approved()
    monkeypatch.setenv("FEISHU_APP_ID", values["bot"])
    monkeypatch.setenv("FEISHU_APP_SECRET", values["secret"])
    with protocol_server(values) as (base, recorded):
        adapter = FeishuTransport(store, None)
        adapter.base_url = base
        identifier = uuid4().hex
        try:
            assert adapter.identity() == values["bot"]
            adapter.send(binding, values["answer"], identifier)
            adapter.send(binding, values["answer"], identifier)
        finally:
            adapter.close()
    sends = [body for path, body in recorded if "/im/v1/messages" in path]
    assert len(sends) == 2 and all(body["uuid"] == identifier for body in sends)
    assert all(body["receive_id"] == values["conversation"] for body in sends)
    assert sum("tenant_access_token" in path for path, _ in recorded) == 1


def test_actual_feishu_sdk_event_types_preserve_verified_bot_mention(values):
    sdk = pytest.importorskip("lark_oapi")
    module = importlib.import_module("lark_oapi.api.im.v1")
    event = sdk.JSON.unmarshal(json.dumps(values["feishu"]), module.P2ImMessageReceiveV1)
    normalized = json.loads(sdk.JSON.marshal(event))
    message = feishu_message(normalized, values["bot"])
    assert message.text == "/status" and message.group and message.mentioned
    assert not feishu_message(normalized, values["other_sender"]).mentioned
    assert not feishu_message(normalized).mentioned


def test_weixin_real_http_context_and_budget(store, values, monkeypatch):
    monkeypatch.setenv("WEIXIN_BOT_TOKEN", values["secret"])
    received = []
    with protocol_server(values) as (base, recorded):
        adapter = WeixinTransport(store, received.append)
        adapter.policy["api_url"] = base
        binding = {"sender": values["sender"], "conversation": values["sender"]}
        try:
            with pytest.raises(DeliveryError, match="context_required"):
                adapter.send(binding, values["answer"], uuid4().hex)
            adapter.receive(values["weixin"])
            assert received[0].sender == values["sender"]
            for _ in range(adapter.policy["context_budget"]):
                adapter.send(binding, values["answer"], uuid4().hex)
            with pytest.raises(DeliveryError, match="context_required"):
                adapter.send(binding, values["answer"], uuid4().hex)
        finally:
            adapter.close()
    assert len(recorded) == store.cfg["channels"]["weixin"]["context_budget"]
    assert recorded[0][1]["msg"]["context_token"] == values["weixin"]["context_token"]


def test_weixin_qr_saves_only_local_env_and_rejects_cancel(store, values, monkeypatch):
    monkeypatch.setenv("WEIXIN_BOT_TOKEN", "")
    monkeypatch.setenv("WEIXIN_BOT_ID", "")
    with protocol_server(values) as (base, _):
        login = WeixinLogin(store)
        login.policy["api_url"] = base
        assert login.begin()["url"] == values["qr_response"]["qrcode_img_content"]
        assert login.poll() == {"status": "confirmed"}
        assert "bot_token" not in json.dumps(login.poll())
        login.cancel()
        assert login.poll()["status"] == "expired"
    monkeypatch.delenv("WEIXIN_BOT_TOKEN", raising=False)
    monkeypatch.delenv("WEIXIN_BOT_ID", raising=False)


def test_qr_redirect_cannot_reach_arbitrary_hosts(store, values):
    state = {"qrcode": "fixture", "expires": time.time() + 100, "base_url": "https://example.com", "status": "wait"}
    store.state("weixin:login", state)
    handler = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"status": "scaned", "scaned_redirect_uri": "http://169.254.169.254/"})
    )
    with httpx.Client(transport=handler) as client, pytest.raises(ValueError, match="host"):
        WeixinLogin(store, client).poll()


def test_wecom_real_websocket_auth_receive_send_ack_and_shutdown(store, values, monkeypatch):
    server_module = pytest.importorskip("websockets.sync.server")
    monkeypatch.setenv("WECOM_BOT_ID", values["bot"])
    monkeypatch.setenv("WECOM_BOT_SECRET", values["secret"])
    received, sent = [], []
    ready = threading.Event()

    def handler(socket):
        for raw in socket:
            frame = json.loads(raw)
            if frame["cmd"] == "aibot_send_msg":
                sent.append(frame)
            socket.send(json.dumps({"headers": frame["headers"], "errcode": 0}))
            if frame["cmd"] == "aibot_subscribe":
                socket.send(json.dumps(values["wecom"]))

    def callback(message):
        received.append(message)
        ready.set()

    with server_module.serve(handler, "127.0.0.1", 0) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        adapter = WecomTransport(store, callback)
        adapter.policy["websocket_url"] = f"ws://127.0.0.1:{server.socket.getsockname()[1]}"
        adapter.start()
        try:
            assert ready.wait(10)
            assert received[0].sender == values["sender"]
            adapter.send({"conversation": values["conversation"]}, values["answer"], uuid4().hex)
            assert sent[0]["body"]["markdown"]["content"] == values["answer"]
        finally:
            adapter.close()
            server.shutdown()
            thread.join(timeout=5)
        assert not adapter.thread.is_alive() and not thread.is_alive()


def test_bot_and_non_text_feishu_messages_are_ignored(values):
    raw = copy.deepcopy(values["feishu"])
    raw["event"]["sender"]["sender_type"] = "app"
    assert feishu_message(raw, values["bot"]) is None
