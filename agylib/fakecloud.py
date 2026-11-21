"""Loopback stand-in for agy's Cloud Code server.

agy talks to whatever CLOUD_CODE_URL names. This server relays every request to the
real server (so agy sees a faithful environment) except the model call, which it
answers with the quota error an exhausted account gets. That reproduces a quota
incident offline without spending any quota.

Relaying uses the system `curl`: its trust store works everywhere, unlike a bare
python.org interpreter. Credentials only travel loopback -> curl -> the real server,
exactly where agy would have sent them, and never touch disk beyond a 0700 temp dir
that lives for one request.

[INPUT] 无项目内依赖
[OUTPUT]
- serve: 启动假服务
[POS] Cloud Code 假服务。本机回环服务：转发 agy 的请求，只对模型调用返回额度耗尽错误，
      供钩子自检使用。
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

UPSTREAM = "https://daily-cloudcode-pa.googleapis.com"
RESETS_IN = "33m32s"
QUOTA_MESSAGE = (
    "Individual quota reached. Please upgrade your subscription to increase your limits. "
    f"Resets in {RESETS_IN}."
)
RELAY_TIMEOUT_SECONDS = 30

# Headers curl or this server must set itself.
_SKIPPED_REQUEST_HEADERS = {"host", "content-length", "connection", "transfer-encoding", "expect"}
_SKIPPED_RESPONSE_HEADERS = {"content-length", "connection", "transfer-encoding", "keep-alive"}


def _read_body(handler: BaseHTTPRequestHandler) -> bytes:
    if handler.headers.get("Transfer-Encoding", "").lower() == "chunked":
        body = b""
        while True:
            size = int(handler.rfile.readline().split(b";")[0].strip() or b"0", 16)
            if size == 0:
                handler.rfile.readline()
                return body
            body += handler.rfile.read(size)
            handler.rfile.readline()
    return handler.rfile.read(int(handler.headers.get("Content-Length", "0")))


def _relay(
    method: str, path: str, request_headers: list[tuple[str, str]], body: bytes
) -> tuple[int, list[tuple[str, str]], bytes]:
    with tempfile.TemporaryDirectory(prefix="agy-fakecloud-") as tmp:
        folder = Path(tmp)
        header_file = folder / "request-headers"
        header_file.write_text(
            "".join(
                f"{name}: {value}\n"
                for name, value in request_headers
                if name.lower() not in _SKIPPED_REQUEST_HEADERS
            ),
            encoding="utf-8",
        )
        response_headers, response_body = folder / "response-headers", folder / "response-body"
        proc = subprocess.run(
            [
                "curl",
                "-sS",
                "--http1.1",
                "-X",
                method,
                "-H",
                f"@{header_file}",
                "--data-binary",
                "@-",
                "-D",
                str(response_headers),
                "-o",
                str(response_body),
                "-w",
                "%{http_code}",
                UPSTREAM + path,
            ],
            input=body,
            capture_output=True,
            timeout=RELAY_TIMEOUT_SECONDS,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip().isdigit():
            raise OSError(proc.stderr.decode(errors="replace").strip() or "curl failed")
        lines = response_headers.read_text(encoding="latin-1").splitlines()
        # curl -D also records interim blocks (e.g. proxy CONNECT); keep the last one.
        last_status_line = max(
            (i for i, line in enumerate(lines) if line.startswith("HTTP/")), default=-1
        )
        block = lines[last_status_line + 1 :]
        headers = [
            (name.strip(), value.strip())
            for name, _, value in (line.partition(":") for line in block if ":" in line)
            if name.strip().lower() not in _SKIPPED_RESPONSE_HEADERS
        ]
        return int(proc.stdout), headers, response_body.read_bytes()


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: _Server

    def do_POST(self) -> None:
        self._handle("POST")

    def do_GET(self) -> None:
        self._handle("GET")

    def _handle(self, method: str) -> None:
        body = _read_body(self)
        self.server.requests.append(self.path)
        if "generatecontent" in self.path.lower():
            error = {"code": 429, "message": QUOTA_MESSAGE, "status": "RESOURCE_EXHAUSTED"}
            self._reply(
                429, [("Content-Type", "application/json")], json.dumps({"error": error}).encode()
            )
            return
        try:
            status, headers, payload = _relay(method, self.path, list(self.headers.items()), body)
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
