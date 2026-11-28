"""The OAuth client secret: read out of agy's binary, tried in turn, the accepted one kept."""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from unittest import mock

from agylib import google_api
from agylib.google_api import HttpReply, Transport
from tests.helpers import temp_dir

FIRST, SECOND = "GOCSPX-" + "a" * 28, "GOCSPX-" + "b" * 28
OK = HttpReply(200, json.dumps({"access_token": "ya29.ok", "expires_in": 3599}).encode())
WRONG_CLIENT = HttpReply(401, b'{"error": "invalid_client"}')


class ScriptedTransport(Transport):
    """Answers the token endpoint by the secret each request carries."""

    def __init__(self, accepted: str) -> None:
        super().__init__()
        self.accepted = accepted
        self.tried: list[str] = []

    def post(self, url: str, body: bytes, headers: dict[str, str]) -> HttpReply:
        secret = dict(part.split("=", 1) for part in body.decode().split("&"))["client_secret"]
        self.tried.append(secret)
        return OK if secret == self.accepted else WRONG_CLIENT


class ClientSecretTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = temp_dir(self)
        binary = tmp / "agy.exe"
        # Go stores string constants back to back: a secret runs straight into the next one.
        binary.write_bytes(b"\x00junk" + FIRST.encode() + b"GEMINI_X" + SECOND.encode() + b"abc_")
        env = {k: v for k, v in os.environ.items() if k != "AGY_OAUTH_CLIENT_SECRET"}
        for patch in (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(google_api, "AGY_BIN", binary),
            mock.patch.object(google_api, "CLIENT_FILE", tmp / "oauth-client.json"),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_secret_is_found_in_the_binary_not_in_the_source(self) -> None:
        source = Path(google_api.__file__).read_text(encoding="utf-8")
        self.assertNotRegex(source, r"GOCSPX-[A-Za-z0-9_-]{20}")
        self.assertEqual(google_api._client()[1], FIRST)

    def test_a_rejected_client_moves_on_and_the_winner_is_remembered(self) -> None:
        transport = ScriptedTransport(accepted=SECOND)
        token = google_api.refresh_access_token(transport, "1//refresh")
        self.assertEqual(token.token, "ya29.ok")
        self.assertEqual(transport.tried, [FIRST, SECOND])
        self.assertEqual(google_api._client()[1], SECOND)

        again = ScriptedTransport(accepted=SECOND)
        google_api.refresh_access_token(again, "1//refresh")
        self.assertEqual(again.tried, [SECOND])

    def test_when_no_secret_works_it_is_a_network_problem_not_the_account(self) -> None:
        with self.assertRaises(google_api.GoogleNetworkError):
            google_api.refresh_access_token(ScriptedTransport(accepted="none"), "1//refresh")

    def test_an_override_is_used_alone(self) -> None:
        transport = ScriptedTransport(accepted="mine")
        with mock.patch.dict(os.environ, {"AGY_OAUTH_CLIENT_SECRET": "mine"}):
            google_api.refresh_access_token(transport, "1//refresh")
        self.assertEqual(transport.tried, ["mine"])


if __name__ == "__main__":
    unittest.main()
