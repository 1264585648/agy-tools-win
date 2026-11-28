"""Forward one HTTP request to the real Cloud Code server with the system `curl`.

Shared by the probe relay (cloud_relay) and the self-test server (fakecloud). curl is
used because its trust store works everywhere, unlike a bare python.org interpreter.
Credentials only travel loopback -> curl -> the real server, exactly where agy would
have sent them, and never touch disk beyond a temp dir that lives for one request.

On Windows curl uses schannel, and some proxy nodes break its TLS 1.3 handshake with
`daily-cloudcode-pa` (curl exit 35) while agy's own Go TLS stack is unaffected; such a
failure is retried once with TLS 1.2.

[INPUT]
- agylib.osapi.procs::hidden_window_kwargs (POS: 进程查询与控制)
- agylib.settings::apply_proxy_env (POS: 代理设置)
[OUTPUT]
- forward: 转发一次请求，返回 (状态码, 响应头, 响应体)
- read_body: 读取 BaseHTTPRequestHandler 收到的请求体（含 chunked）
[POS] Cloud Code 请求转发。两个回环中继共用的 curl 转发实现。
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from collections.abc import Sequence
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from agylib.osapi.procs import hidden_window_kwargs
from agylib.settings import apply_proxy_env

TIMEOUT_SECONDS = 30
CURL_SSL_CONNECT_ERROR = 35

# Headers curl or the relaying server must set itself.
_SKIPPED_REQUEST_HEADERS = frozenset(
    {"host", "content-length", "connection", "transfer-encoding", "expect", "accept-encoding"}
)
_SKIPPED_RESPONSE_HEADERS = frozenset(
    {"content-length", "connection", "transfer-encoding", "keep-alive"}
)

Headers = list[tuple[str, str]]


def read_body(handler: BaseHTTPRequestHandler) -> bytes:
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


def _curl_args(method: str, url: str, folder: Path, extra: Sequence[str]) -> list[str]:
    return [
        "curl",
        "-sS",
        "--http1.1",
        *extra,
        "-X",
        method,
        "-H",
        f"@{folder / 'request-headers'}",
        "--data-binary",
        "@-",
        "-D",
        str(folder / "response-headers"),
        "-o",
        str(folder / "response-body"),
        "-w",
        "%{http_code}",
        url,
    ]


def _run_curl(args: list[str], body: bytes) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        args,
        input=body,
        capture_output=True,
        timeout=TIMEOUT_SECONDS,
        check=False,
        env=apply_proxy_env(dict(os.environ)),
        **hidden_window_kwargs(),
    )


def parse_response_headers(text: str) -> Headers:
    """The last header block curl recorded (it also records interim proxy CONNECT ones)."""
    lines = text.splitlines()
    last_status_line = max(
        (i for i, line in enumerate(lines) if line.startswith("HTTP/")), default=-1
    )
    return [
        (name.strip(), value.strip())
        for name, sep, value in (line.partition(":") for line in lines[last_status_line + 1 :])
        if sep and name.strip().lower() not in _SKIPPED_RESPONSE_HEADERS
    ]


def forward(
    method: str, url: str, request_headers: Headers, body: bytes
) -> tuple[int, Headers, bytes]:
    """Send the request upstream; raises OSError when curl cannot complete it."""
    # agy may be killed mid-request; curl then still holds these files on Windows.
    with tempfile.TemporaryDirectory(prefix="agy-relay-", ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        (folder / "request-headers").write_text(
            "".join(
                f"{name}: {value}\n"
                for name, value in request_headers
                if name.lower() not in _SKIPPED_REQUEST_HEADERS
            ),
            encoding="utf-8",
        )
        proc = _run_curl(_curl_args(method, url, folder, ()), body)
        if proc.returncode == CURL_SSL_CONNECT_ERROR:
            proc = _run_curl(_curl_args(method, url, folder, ("--tls-max", "1.2")), body)
        if proc.returncode != 0 or not proc.stdout.strip().isdigit():
            raise OSError(proc.stderr.decode(errors="replace").strip() or "curl failed")
        headers_text = (folder / "response-headers").read_text(encoding="latin-1")
        return (
            int(proc.stdout),
            parse_response_headers(headers_text),
            (folder / "response-body").read_bytes(),
        )
