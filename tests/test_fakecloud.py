"""The loopback Cloud Code stand-in: model calls get the quota error, the rest is relayed."""

from __future__ import annotations

import http.client
import json
import os
import subprocess
import threading
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from agylib import fakecloud

RELAYED = (200, [("X-Relayed", "yes")], b"relayed-body")


def request(
    server: fakecloud._Server, method: str, path: str, body: bytes | list[bytes] = b""
) -> tuple[int, dict[str, str], bytes]:
    """One HTTP exchange; a list body is sent with chunked transfer encoding."""
    connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
    headers = {"Authorization": "Bearer t"}
    try:
        if isinstance(body, list):
            headers["Transfer-Encoding"] = "chunked"
            connection.request(method, path, body=iter(body), headers=headers, encode_chunked=True)
        else:
            connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


class ServerTest(unittest.TestCase):
    def test_model_calls_get_the_quota_error_and_are_not_relayed(self) -> None:
        with fakecloud.serve() as server, mock.patch.object(fakecloud, "_relay") as relay:
            for path in (
                "/v1internal:streamGenerateContent?alt=sse",
                "/v1/models/x:GenerateContent",
            ):
                status, headers, body = request(server, "POST", path, b"{}")
                error = json.loads(body)["error"]
                self.assertEqual((status, error["status"]), (429, "RESOURCE_EXHAUSTED"))
                self.assertEqual(error["message"], fakecloud.QUOTA_MESSAGE)
                self.assertEqual(headers["Content-Type"], "application/json")
            relay.assert_not_called()
            self.assertEqual(len(server.requests), 2)

    def test_other_calls_are_relayed_with_method_headers_and_body(self) -> None:
        with fakecloud.serve() as server, mock.patch.object(fakecloud, "_relay") as relay:
            relay.return_value = RELAYED
            status, headers, body = request(
                server, "POST", "/v1internal:loadCodeAssist", b'{"a":1}'
            )
            self.assertEqual((status, headers["X-Relayed"], body), (200, "yes", b"relayed-body"))
            method, path, sent_headers, sent_body = relay.call_args.args
            self.assertEqual(
                (method, path, sent_body), ("POST", "/v1internal:loadCodeAssist", b'{"a":1}')
            )
            self.assertIn(("Authorization", "Bearer t"), sent_headers)
            request(server, "GET", "/v1internal:ping")
            self.assertEqual(relay.call_args.args[0], "GET")

    def test_chunked_request_bodies_are_reassembled(self) -> None:
        with fakecloud.serve() as server, mock.patch.object(fakecloud, "_relay") as relay:
            relay.return_value = RELAYED
            request(server, "POST", "/v1internal:other", [b"hel", b"lo"])
            self.assertEqual(relay.call_args.args[3], b"hello")

    def test_a_failing_relay_becomes_a_502_with_the_reason(self) -> None:
        with fakecloud.serve() as server, mock.patch.object(fakecloud, "_relay") as relay:
            relay.side_effect = OSError("upstream unreachable")
            status, _, body = request(server, "POST", "/v1internal:other", b"{}")
            self.assertEqual((status, body), (502, b"upstream unreachable"))


class _Upstream(BaseHTTPRequestHandler):
    """Echoes what it received, so the curl relay can be checked end to end."""

    def do_POST(self) -> None:
        self._echo()

    def do_GET(self) -> None:
        self._echo()

    def _echo(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        payload = json.dumps(
            {
                "method": self.command,
                "path": self.path,
                "body": body.decode(),
                "auth": self.headers.get("Authorization"),
                "host": self.headers.get("Host"),
            }
        ).encode()
        self.send_response(201)
        self.send_header("X-Up", "1")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        """Stay silent."""


@contextmanager
def upstream() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Upstream)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # The relay shells out to curl, which would otherwise send loopback traffic to a proxy.
    loopback = {"NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}
    try:
        with mock.patch.dict(os.environ, loopback):
            yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


class CurlAnswering:
    """A curl stand-in: answers 200 with `raw_headers` in the `-D` file and body "body"."""

    def __init__(self, raw_headers: str) -> None:
        self._raw_headers = raw_headers

    def __call__(self, command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
        Path(command[command.index("-D") + 1]).write_text(self._raw_headers, encoding="latin-1")
        Path(command[command.index("-o") + 1]).write_bytes(b"body")
        return subprocess.CompletedProcess(command, 0, stdout=b"200", stderr=b"")


class RelayTest(unittest.TestCase):
    """The real curl pipeline against a local upstream (no network)."""

    def test_post_and_get_round_trip(self) -> None:
        with upstream() as url, mock.patch.object(fakecloud, "UPSTREAM", url):
            sent = [("Authorization", "Bearer t"), ("Host", "ignored"), ("Content-Length", "3")]
            status, headers, body = fakecloud._relay("POST", "/p?q=1", sent, b"abc")
            echoed = json.loads(body)
            self.assertEqual(status, 201)
            self.assertEqual(
                (echoed["method"], echoed["path"], echoed["body"], echoed["auth"]),
                ("POST", "/p?q=1", "abc", "Bearer t"),
            )
            self.assertTrue(echoed["host"].startswith("127.0.0.1"))
            names = {name.lower() for name, _ in headers}
            self.assertIn("x-up", names)
            self.assertFalse(names & {"content-length", "connection", "transfer-encoding"})
            status, _, body = fakecloud._relay("GET", "/g", [], b"")
            self.assertEqual((status, json.loads(body)["method"]), (201, "GET"))

    def test_unreachable_upstream_raises_oserror(self) -> None:
        with (
            mock.patch.object(fakecloud, "UPSTREAM", "http://127.0.0.1:1"),
            self.assertRaises(OSError),
        ):
            fakecloud._relay("POST", "/p", [], b"")

    def test_a_response_without_a_status_line_still_parses(self) -> None:
        with mock.patch("agylib.fakecloud.subprocess.run", CurlAnswering("X-A: 1\n")):
            status, headers, body = fakecloud._relay("GET", "/x", [], b"")
        self.assertEqual((status, headers, body), (200, [("X-A", "1")], b"body"))

    def test_headers_of_a_proxys_interim_answer_are_dropped(self) -> None:
        # curl -D also records the proxy's CONNECT answer ahead of the real response.
        connect = "HTTP/1.1 200 Connection established\r\nProxy-Agent: p\r\n\r\n"
        raw = connect + "HTTP/2 200\r\nX-A: 1\r\n\r\n"
        with mock.patch("agylib.fakecloud.subprocess.run", CurlAnswering(raw)):
            _, headers, _ = fakecloud._relay("GET", "/x", [], b"")
        self.assertEqual(headers, [("X-A", "1")])


if __name__ == "__main__":
    unittest.main()
