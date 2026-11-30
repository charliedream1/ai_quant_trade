"""Bounded transport threads; network errors never escape into business workers."""

import threading
import time

import httpx

from .contracts import DeliveryError


def checked_json(client, method, url, **kwargs):
    try:
        response = client.request(method, url, **kwargs)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        raise DeliveryError("http_" + str(code), retryable=code == 429, ambiguous=code >= 500) from None
    except (httpx.ConnectError, httpx.ConnectTimeout):
        raise DeliveryError("connection", retryable=True) from None
    except (httpx.HTTPError, ValueError):
        raise DeliveryError("transport_outcome_unknown", ambiguous=True) from None


class ThreadTransport:
    def __init__(self, name, store, callback, client=None):
        self.name, self.store, self.callback = name, store, callback
        self.cfg = store.cfg
        self.policy = self.cfg["channels"][name]
        self.client = client or httpx.Client(timeout=self.cfg["runtime"]["api_timeout_seconds"], trust_env=False)
        self.stop = threading.Event()
        self.thread = None

    def status(self, status, error=""):
        previous = self.store.state("health:" + self.name) or {}
        self.store.state(
            "health:" + self.name, {**previous, "status": status, "error_type": error, "updated": time.time()}
        )

    def start(self):
        self.thread = threading.Thread(target=self._run, name="channel-" + self.name, daemon=True)
        self.thread.start()

    def _run(self):
        delay = self.cfg["runtime"]["retry_seconds"]
        while not self.stop.is_set():
            try:
                self.poll()
                delay = self.cfg["runtime"]["retry_seconds"]
            except Exception as exc:
                category = exc.category if isinstance(exc, DeliveryError) else type(exc).__name__
                self.status("authorization_required" if category == "authorization" else "reconnecting", category)
                self.stop.wait(delay)
                delay = min(delay * 2, self.cfg["runtime"]["retry_max_seconds"])

    def poll(self):
        raise NotImplementedError

    def send(self, binding, text, delivery_id):
        raise NotImplementedError

    def close(self):
        self.stop.set()
        self.client.close()
        if self.thread:
            self.thread.join(timeout=self.cfg["runtime"]["shutdown_seconds"])
