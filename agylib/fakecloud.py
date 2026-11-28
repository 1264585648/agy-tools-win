"""Loopback stand-in for agy's Cloud Code server.

agy talks to whatever CLOUD_CODE_URL names. This server relays every request to the
real server (so agy sees a faithful environment) except the model call, which it
answers with the quota error an exhausted account gets. That reproduces a quota
incident offline without spending any quota.

Relaying goes through agylib.curl_forward.

[INPUT]
- agylib.curl_forward::forward, read_body (POS: Cloud Code 请求转发)
[OUTPUT]
- serve: 启动假服务
[POS] Cloud Code 假服务。本机回环服务：转发 agy 的请求，只对模型调用返回额度耗尽错误，
      供钩子自检使用。
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agylib import curl_forward

UPSTREAM = "https://daily-cloudcode-pa.googleapis.com"
RESETS_IN = "33m32s"
QUOTA_MESSAGE = (
    "Individual quota reached. Please upgrade your subscription to increase your limits. "
    f"Resets in {RESETS_IN}."
)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: _Server

    def do_POST(self) -> None:
        self._handle("POST")

    def do_GET(self) -> None:
        self._handle("GET")

    def _handle(self, method: str) -> None:
        body = curl_forward.read_body(self)
        self.server.requests.append(self.path)
        if "generatecontent" in self.path.lower():
            error = {"code": 429, "message": QUOTA_MESSAGE, "status": "RESOURCE_EXHAUSTED"}
            self._reply(
                429, [("Content-Type", "application/json")], json.dumps({"error": error}).encode()
            )
            return
        try:
            status, headers, payload = curl_forward.forward(
                method, UPSTREAM + self.path, list(self.headers.items()), body
            )
        except (OSError, subprocess.SubprocessError) as exc:
            self._reply(502, [("Content-Type", "text/plain")], str(exc).encode())
            return
        self._reply(status, headers, payload)

    def _reply(self, status: int, headers: list[tuple[str, str]], payload: bytes) -> None:
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(payload)
        self.close_connection = True

    def log_message(self, format: str, *args: object) -> None:
        """Stay silent: the server runs inside test output."""


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.requests: list[str] = []

    def handle_error(self, request: object, client_address: object) -> None:
        """agy drops connections it gave up on; that is not worth a traceback."""
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)  # type: ignore[arg-type]

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"


@contextmanager
def serve() -> Iterator[_Server]:
    """Run the fake server; `server.url` is what CLOUD_CODE_URL should be."""
    server = _Server()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
