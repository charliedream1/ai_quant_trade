"""Telemetry failures cannot change business outcomes or expose operational secrets."""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from src.observability import instrumentation
from src.observability.config import observation_config
from src.observability.privacy import content, metadata, privacy_scope
from src.observability.runtime import ACTIVE, Observation, Observer


@pytest.mark.parametrize("failure", ["start", "update", "close"])
def test_observation_failures_preserve_result_and_exception(monkeypatch, failure):
    class Broken:
        def update(self, **kwargs):
            if failure == "update":
                raise RuntimeError("exporter secret must not replace a model result")

    class Client:
        @contextmanager
        def start_as_current_observation(self, **kwargs):
            if failure == "start":
                raise RuntimeError("start failed")
            try:
                yield Broken()
            finally:
                if failure == "close":
                    raise RuntimeError("close failed")

    observer = Observer(client=Client())
    monkeypatch.setattr(instrumentation, "get_observer", lambda: observer)

    @instrumentation.traced("test", "generation")
    def success():
        return {"text": "unchanged", "usage": ["malformed-provider-usage"]}

    original = ValueError("the original business error")

    @instrumentation.traced("test", "generation")
    def failed():
        raise original

    assert success()["text"] == "unchanged"
    with pytest.raises(ValueError) as error:
        failed()
    assert error.value is original and not ACTIVE.get()


def test_content_opt_in_still_masks_credentials_paths_and_unknown_metadata(monkeypatch):
    monkeypatch.setenv("ARBITRARY_PROVIDER_KEY", "credential-canary-value")
    value = content(
        {
            "api_key": "never",
            "text": "credential-canary-value C:/Users/private/name /home/private/file",
            "url": "https://user:password@invalid.example/v1?api_key=secret-value",
        }
    )
    assert value["api_key"] == "<redacted>"
    assert "credential-canary-value" not in str(value) and "private" not in str(value)
    assert "user:password" not in str(value) and "secret-value" not in str(value)
    assert metadata(
        {"workspace": "private", "prompt": "private", "tools": {"prompt": "private"}, "duration_ms": 4}
    ) == {"duration_ms": 4}


def test_disabled_observation_is_a_noop(monkeypatch):
    monkeypatch.setattr(instrumentation, "get_observer", lambda: Observer())
    expected = object()

    @instrumentation.traced("disabled")
    def function():
        return expected

    assert function() is expected and not ACTIVE.get()


def test_cyclic_and_large_content_are_bounded():
    value = {"x": []}
    value["x"].append(value)
    assert "depth-limit" in str(content(value))
    assert len(content(list(range(1000)))) == observation_config()["max_collection_items"]


def test_unknown_usage_is_not_invented():
    calls = []
    handle = Observation(SimpleNamespace(update=lambda **kwargs: calls.append(kwargs)), kind="generation")
    handle.finish(model="local", usage=None)
    assert "usage_details" not in calls[-1]


def test_new_generation_refreshes_rotated_credentials(monkeypatch):
    monkeypatch.setenv("ROTATING_PROVIDER_KEY", "initial-private-canary")
    with privacy_scope():
        monkeypatch.setenv("ROTATING_PROVIDER_KEY", "rotated-private-canary")
        with privacy_scope(refresh=True):
            assert "rotated-private-canary" not in content("rotated-private-canary")
