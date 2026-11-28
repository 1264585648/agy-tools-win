"""curl_forward: response header parsing and the schannel TLS 1.2 retry."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path
from unittest import mock

from agylib import curl_forward


def _done(
    code: int, stdout: bytes = b"", stderr: bytes = b""
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.CompletedProcess([], code, stdout, stderr)


class ParseHeadersTest(unittest.TestCase):
    def test_keeps_only_the_last_block_and_drops_hop_headers(self) -> None:
        text = (
            "HTTP/1.1 200 Connection established\r\n\r\n"
            "HTTP/1.1 401 Unauthorized\r\n"
            "Content-Type: application/json\r\n"
            "Content-Length: 12\r\n"
            "X-Trace: a:b\r\n\r\n"
        )
        self.assertEqual(
            curl_forward.parse_response_headers(text),
            [("Content-Type", "application/json"), ("X-Trace", "a:b")],
        )


class ForwardTest(unittest.TestCase):
    def _forward(self, results: list[subprocess.CompletedProcess[bytes]]) -> list[list[str]]:
        calls: list[list[str]] = []

        def fake_run(args: list[str], body: bytes) -> subprocess.CompletedProcess[bytes]:
            calls.append(args)
            outputs = (("-D", "HTTP/1.1 200 OK\r\nA: 1\r\n"), ("-o", "{}"))
            for flag, content in outputs:
                Path(args[args.index(flag) + 1]).write_text(content, encoding="latin-1")
            return results.pop(0)

        with mock.patch.object(curl_forward, "_run_curl", side_effect=fake_run):
            status, headers, body = curl_forward.forward(
                "POST", "https://example.invalid/x", [("Host", "h"), ("Authorization", "t")], b"{}"
            )
        self.assertEqual((status, headers, body), (200, [("A", "1")], b"{}"))
        return calls

    def test_success_needs_one_call(self) -> None:
        calls = self._forward([_done(0, b"200")])
        self.assertEqual(len(calls), 1)
        self.assertNotIn("--tls-max", calls[0])

    def test_tls_handshake_failure_retries_with_tls12(self) -> None:
        calls = self._forward([_done(curl_forward.CURL_SSL_CONNECT_ERROR), _done(0, b"200")])
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1][calls[1].index("--tls-max") + 1], "1.2")

    def test_other_failures_raise_without_retry(self) -> None:
        with (
            mock.patch.object(curl_forward, "_run_curl", return_value=_done(7, b"", b"refused")),
            self.assertRaisesRegex(OSError, "refused"),
        ):
            curl_forward.forward("GET", "https://example.invalid/", [], b"")


if __name__ == "__main__":
    unittest.main()
