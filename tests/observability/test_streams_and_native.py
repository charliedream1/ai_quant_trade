"""Actual SSE and process-adapter observations, including early stream cancellation."""

import json

import pytest

from src.agent.providers import ProviderClient
from src.core.repository import Repository
from src.engine.insights.backend import _api_text
from src.observability.runtime import ACTIVE
from tests.agent.providers.test_providers import native_fixture
from tests.observability.test_export import configured_model, exported


@pytest.mark.parametrize("cancel", [False, True])
def test_actual_sse_generation_finishes_and_cancellation_is_not_success(client, tracing_server, cancel):
    server = tracing_server
    server["responses"].clear()
    server["mode"]["stream"] = True
    model = configured_model(client, server)
    config = {
        "tasks": {},
        "defaults": {
            "output_tokens": 50,
            "temperature": 0,
            "deadline_seconds": 10,
            "connect_timeout": 2,
            "read_timeout": 10,
        },
        "prompts": {"system": "local-stream"},
        "messages": {"unavailable": "unavailable", "timeout": "timeout", "invalid_result": "invalid"},
    }
    stream = _api_text(server["policy"]["prompt_canary"], {"kind": "test", "backend": "api", "model_id": model}, config)
    assert next(stream) == server["policy"]["answer"]
    assert not ACTIVE.get()
    if cancel:
        stream.close()
    else:
        assert list(stream) == []
    spans = exported(server)
    generation = next(row for row in spans if row["name"] == "llm.stream")
    attributes = {row["key"]: row["value"] for row in generation["attributes"]}
    assert any("usage" in key for key in attributes) != cancel
    assert (generation.get("status", {}).get("code") == "STATUS_CODE_ERROR") == cancel
    record = Repository().get("llm_models", model)
    assert record["success_count"] == int(not cancel) and record["failure_count"] == int(cancel)
    assert server["policy"]["prompt_canary"] not in json.dumps(spans)


def test_actual_native_process_wrapper_preserves_reported_usage_only(client, tracing_server, monkeypatch):
    native_fixture(monkeypatch, "plain", tracing_server["policy"]["native_process_timeout_seconds"])
    result = ProviderClient().complete(tracing_server["policy"]["prompt_canary"], selection={"backend": "qoder"})
    assert result["usage"] == {"input_tokens": 8, "output_tokens": 5}
    spans = exported(tracing_server)
    native = [row for row in spans if row["name"] == "provider.native"]
    assert len(native) == 1 and native[0].get("parent_span_id")
    assert any("usage" in row["key"] for row in native[0]["attributes"])
    assert tracing_server["policy"]["prompt_canary"] not in json.dumps(spans)
