"""Actual SDK export, business behavior, privacy and causal workflow identity."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from statistics import median
from time import perf_counter

import pytest
from google.protobuf.json_format import MessageToDict

from src.agent.generic_agent_runtime import GenericAgentRuntime
from src.agent.llm_client import LLMClient
from src.observability.instrumentation import submit_with_context, traced_stream
from src.observability.runtime import ACTIVE, get_observer


def configured_model(client, server, backend="http", **options):
    data = client.post(
        "/api/v1/llm-models",
        json={
            "name": "trace-" + backend,
            "model_name": "trace-model",
            "base_url": server["url"] + "/v1",
            "api_backend": backend,
            "api_key_env": "MODEL_TRACE_TEST_KEY",
            "purpose": ["问答"],
            "timeout_seconds": server["policy"]["model_timeout_seconds"],
            **options,
        },
    ).json()
    assert data["code"] == 0, data
    return data["data"]["id"]


def exported(server):
    get_observer().client.flush()
    assert server["spans"]
    return [MessageToDict(span, preserving_proto_field_name=True) for span in server["spans"]]


def test_actual_generic_agent_exports_one_generation_per_model_call(client, tracing_server, tmp_path):
    server = tracing_server
    model_id = configured_model(client, server)
    (tmp_path / "README.md").write_text(server["policy"]["prompt_canary"], encoding="utf-8")
    result = GenericAgentRuntime(project_root=tmp_path).run_once(
        server["policy"]["prompt_canary"], session_id=71, model_id=model_id
    )
    assert result.turns == 2 and result.tool_events[0]["tool"] == "file_read"
    spans = exported(server)
    names = [span["name"] for span in spans]
    assert names.count("generic_agent.llm") == 2 and "generic_agent.tool.file_read" in names
    assert names.count("llm.complete") == 0 and len(server["requests"]) == 2
    roots = [span for span in spans if not span.get("parent_span_id")]
    assert len(roots) == 1
    assert any(
        "session" in attr["key"] and attr["value"].get("string_value") == "71" for attr in roots[0]["attributes"]
    )
    assert len({span["trace_id"] for span in spans}) == 1
    text = json.dumps(server["exports"])
    for value in [
        server["policy"]["prompt_canary"],
        server["policy"]["model_key"],
        str(tmp_path),
        server["policy"]["secret_key"],
    ]:
        assert value not in text
    assert "exception.stacktrace" not in text
    generations = [span for span in spans if span["name"] == "generic_agent.llm"]
    assert all(any("usage" in a["key"] for a in span["attributes"]) for span in generations)
    assert not ACTIVE.get()


@pytest.mark.parametrize("backend", ["http", "openai", "litellm"])
def test_sdk_generation_retry_and_actual_usage(client, tracing_server, backend):
    server = tracing_server
    server["responses"].clear()
    server["statuses"].append(429)
    model_id = configured_model(client, server, backend, rpm=100, max_retries=1)
    result = LLMClient().complete(server["policy"]["prompt_canary"], model_id=model_id)
    assert result["retry_count"] == 1 and result["usage"]["total_tokens"] == 24
    assert result["trace_id"] and result["observation_id"] and len(server["requests"]) == 2
    names = [span["name"] for span in exported(server)]
    assert names.count("llm.complete") == 1
    assert names.count("llm.http_attempt" if backend == "http" else "llm.sdk_attempt") == 2


def test_thread_children_and_interleaved_streams_keep_their_own_context(tracing_server):
    observer = get_observer()

    @traced_stream("stream", "agent")
    def stream(role):
        yield role
        with observer.observe("child", "tool", fields={"role": role}):
            yield role

    a, b = stream("a"), stream("b")
    assert next(a) == "a" and next(b) == "b" and not ACTIVE.get()
    assert next(a) == "a" and next(b) == "b" and not ACTIVE.get()
    a.close()
    b.close()
    with observer.observe("thread-parent", "agent"):
        with ThreadPoolExecutor(max_workers=2) as pool:

            def child():
                with observer.observe("thread-child", "tool"):
                    return True

            assert submit_with_context(pool, child).result()
    spans = exported(tracing_server)
    roots = {span["span_id"]: span for span in spans if not span.get("parent_span_id")}
    children = [span for span in spans if span["name"] in {"child", "thread-child"}]
    assert len(children) == 3 and len(roots) == 3
    assert all(span["parent_span_id"] in roots for span in children)
    assert not ACTIVE.get()


@pytest.mark.skipif(
    os.environ.get("OBSERVABILITY_BENCHMARK") != "1",
    reason="Run the paired latency gate in isolation after installer/matrix jobs",
)
def test_observation_overhead_and_disabled_result_contract(client, tracing_server, monkeypatch, tmp_path):
    server = tracing_server
    server["responses"].clear()
    model = configured_model(client, server)
    llm = LLMClient()
    samples = {"False": [], "True": []}
    pairs = []
    # Warm both application paths and the SDK before alternating measured pairs.
    for enabled in [False, True]:
        monkeypatch.setenv("ALL_IN_ONE_LANGFUSE_ENABLED", str(enabled).lower())
        llm.complete(server["policy"]["prompt_canary"], model_id=model)
    for index in range(server["policy"]["latency_samples"]):
        pair = {}
        for enabled in [False, True] if index % 2 == 0 else [True, False]:
            monkeypatch.setenv("ALL_IN_ONE_LANGFUSE_ENABLED", str(enabled).lower())
            started = perf_counter()
            result = llm.complete(server["policy"]["prompt_canary"], model_id=model)
            pair[str(enabled)] = (perf_counter() - started) * 1000
            samples[str(enabled)].append(pair[str(enabled)])
            assert bool(result.get("trace_id")) == enabled
        pairs.append(pair["True"] - pair["False"])
    elapsed = {key: median(values) for key, values in samples.items()}
    elapsed.update(increment_ms=median(pairs), samples=samples, paired_increments_ms=pairs)
    (tmp_path / "observation-latency.json").write_text(json.dumps(elapsed, indent=2), encoding="utf-8")
    assert elapsed["increment_ms"] < server["policy"]["max_observation_overhead_ms"]
    llm.session.close()
