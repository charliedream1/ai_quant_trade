"""Real SDK OTLP receiver and ordinary model endpoint with bounded local fixtures."""

import gzip
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from uuid import uuid4

import pytest
import yaml

pytest.importorskip("langfuse", reason="Optional observability SDK is not installed")

from google.protobuf.json_format import MessageToDict
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

from src.observability.runtime import shutdown_observability

POLICY = yaml.safe_load(Path(__file__).with_name("fixtures").joinpath("runtime.yaml").read_text(encoding="utf-8"))


@pytest.fixture()
def tracing_server(monkeypatch, tmp_path):
    spans, requests, responses, exports = [], [], list(POLICY["responses"]), []
    response_mode = {"stream": False}
    statuses = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path.endswith("/traces"):
                if self.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                exported = ExportTraceServiceRequest()
                exported.ParseFromString(raw)
                exports.append(MessageToDict(exported, preserving_proto_field_name=True))
                spans.extend(
                    span
                    for resource in exported.resource_spans
                    for scope in resource.scope_spans
                    for span in scope.spans
                )
                data, status, kind = b"", 200, "application/x-protobuf"
            else:
                request = json.loads(raw)
                requests.append(request)
                text = responses.pop(0) if responses else POLICY["answer"]
                data = json.dumps(
                    {
                        "id": "local-response",
                        "object": "chat.completion",
                        "created": 1,
                        "model": request["model"],
                        "choices": [
                            {"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}
                        ],
                        "usage": POLICY["usage"],
                    }
                ).encode()
                status, kind = statuses.pop(0) if statuses else 200, "application/json"
                if response_mode["stream"]:
                    chunks = [
                        {"model": request["model"], "choices": [{"delta": {"content": text}}]},
                        {"model": request["model"], "choices": [], "usage": POLICY["usage"]},
                    ]
                    data = (
                        "".join("data: " + json.dumps(chunk) + "\n\n" for chunk in chunks) + "data: [DONE]\n\n"
                    ).encode()
                    kind = "text/event-stream"
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Retry-After", "0")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    shutdown_observability()
    monkeypatch.setenv("ALL_IN_ONE_LANGFUSE_ENABLED", "true")
    monkeypatch.setenv("LANGFUSE_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", POLICY["public_key"] + uuid4().hex)
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", POLICY["secret_key"])
    monkeypatch.setenv("MODEL_TRACE_TEST_KEY", POLICY["model_key"])
    try:
        yield {
            "url": f"http://127.0.0.1:{server.server_port}",
            "spans": spans,
            "exports": exports,
            "requests": requests,
            "responses": responses,
            "statuses": statuses,
            "mode": response_mode,
            "policy": POLICY,
        }
    finally:
        shutdown_observability()
        (tmp_path / "actual-otlp-export.json").write_text(
            json.dumps(exports, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive()
