"""Real local HTTP transport with explicitly controlled provider responses."""

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


@contextmanager
def protocol_server(values):
    recorded = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            return

        def do_GET(self):  # noqa: N802
            self.respond(None)

        def do_POST(self):  # noqa: N802
            size = int(self.headers.get("content-length", 0))
            self.respond(json.loads(self.rfile.read(size) or b"{}"))

        def respond(self, body):
            recorded.append((self.path, body))
            if "tenant_access_token" in self.path:
                response = values["auth_response"]
            elif "bot/v3/info" in self.path:
                response = values["bot_response"]
            elif "get_bot_qrcode" in self.path:
                response = values["qr_response"]
            elif "get_qrcode_status" in self.path:
                response = values["qr_confirmed"]
            else:
                response = values["send_response"]
            encoded = json.dumps(response).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", recorded
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive()
