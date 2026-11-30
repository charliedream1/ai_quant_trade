"""Every channel test uses an isolated database and local credentials only."""

from pathlib import Path
from uuid import uuid4

import pytest
import yaml

import src.core.config as settings_module
import src.core.env_file as env_module
from src.channels.config import channel_config
from src.channels.contracts import Inbound
from src.channels.store import ChannelStore
from src.core.database import Database


@pytest.fixture
def values():
    return yaml.safe_load(Path(__file__).with_name("fixtures.yaml").read_text(encoding="utf-8"))


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("ALL_IN_ONE_DB_PATH", str(tmp_path / "channels.db"))
    monkeypatch.setenv("ALL_IN_ONE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ALL_IN_ONE_DATA_MODE", "mock")
    monkeypatch.setenv("ALL_IN_ONE_CHANNELS_ENABLED", "false")
    monkeypatch.setenv("ALL_IN_ONE_HELP_DOCS_AUTO_BUILD", "false")
    monkeypatch.setenv("GRADIO_TEMP_DIR", str(tmp_path / "gradio"))
    monkeypatch.setattr(env_module, "ENV_FILE", tmp_path / ".llm_env")
    settings_module._SETTINGS = None
    Database.reset_instance()
    policy = channel_config()
    instance = ChannelStore(cfg=policy)
    yield instance
    Database.reset_instance()
    settings_module._SETTINGS = None


@pytest.fixture
def inbound(values):
    def make(text="/status", *, sender=None, channel="feishu", group=False, mentioned=False, message_id=None):
        return Inbound(
            channel,
            message_id or uuid4().hex,
            sender or values["sender"],
            values["conversation"],
            text,
            group,
            mentioned,
        )

    return make


@pytest.fixture
def approved(store, inbound, values):
    def grant(*, sender=None, permissions=None, templates=None):
        message = inbound(sender=sender)
        code = store.pairing(message)
        row = store.identify(message)
        store.grant(
            row["id"],
            code,
            {
                "permissions": permissions or ["query", "ask", "run", "cancel", "schedule", "push"],
                "sources": store.cfg["sources"],
                "severities": store.cfg["severities"],
                "libraries": [values["library"]],
                "templates": templates or [],
            },
        )
        return store.binding(row["id"])

    return grant
