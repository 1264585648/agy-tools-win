"""The add-account sign-in made by the core itself (no agy, no time limit)."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import threading
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from agylib import code_signin, google_api
from agylib.add_account import AddAccountCancelledError, AddAccountError
from agylib.tokens import ImportOutcome


class _Store:
    def backup_raw(self, _email: str) -> str | None:
        return None


class LinkTests(unittest.TestCase):
    def test_link_carries_agys_client_and_a_matching_pkce_challenge(self) -> None:
        link = code_signin.new_link("client-123")
        query = urllib.parse.parse_qs(urllib.parse.urlparse(link.url).query)
        self.assertEqual(query["client_id"], ["client-123"])
        self.assertEqual(query["redirect_uri"], [code_signin.REDIRECT_URI])
        self.assertEqual(query["access_type"], ["offline"])
        self.assertEqual(query["state"], [link.state])
        self.assertEqual(query["scope"], [" ".join(code_signin.SCOPES)])
        digest = hashlib.sha256(link.verifier.encode()).digest()
        expected = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        self.assertEqual(query["code_challenge"], [expected])
        self.assertTrue(43 <= len(link.verifier) <= 128)

    def test_links_are_never_reused(self) -> None:
        self.assertNotEqual(code_signin.new_link("c").verifier, code_signin.new_link("c").verifier)

    def test_code_from_takes_the_code_or_the_callback_url(self) -> None:
        self.assertEqual(code_signin.code_from("  4/0Abc \n"), "4/0Abc")
        url = "https://antigravity.google/oauth-callback?state=s&code=4%2F0Abc&scope=x"
        self.assertEqual(code_signin.code_from(url), "4/0Abc")


class FlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.read, self.write = os.pipe()
        self.events: list[dict[str, object]] = []
        self.saved: list[list[str]] = []

    def tearDown(self) -> None:
        # Write end first: the command reader sees end of input and stops reading. Closing
        # the read end under a blocked reader does not return on Windows.
        with contextlib.suppress(OSError):
            os.close(self.write)
        time.sleep(0.05)
        with contextlib.suppress(OSError):
            os.close(self.read)

    def _send(self, **command: str) -> None:
        os.write(self.write, (json.dumps(command) + "\n").encode())

    def _save(self, tokens: list[str], _store: object, _file: Path) -> list[ImportOutcome]:
        self.saved.append(list(tokens))
        return [ImportOutcome("…abc", email="new@gmail.com", is_new=True)]

    def _signin(self) -> code_signin.CodeSignIn:
        return code_signin.CodeSignIn(
            _Store(),  # type: ignore[arg-type]
            self.events.append,
            self.read,
            accounts_file=Path("unused"),
            transport_factory=lambda: None,  # type: ignore[arg-type,return-value]
            save_tokens=self._save,  # type: ignore[arg-type]
        )

    def _run(self, signin: code_signin.CodeSignIn) -> tuple[threading.Thread, dict[str, object]]:
        out: dict[str, object] = {}

        def target() -> None:
            try:
                out["added"] = signin.run()
            except Exception as exc:  # reported to the test
                out["error"] = exc

        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        return thread, out

    def test_announces_a_link_without_a_deadline_then_saves_the_redeemed_token(self) -> None:
        with mock.patch.object(
            google_api, "exchange_authorization_code", return_value="1//refresh"
        ) as exchange:
            thread, out = self._run(self._signin())
            self._send(cmd="code", value="4/0good")
            thread.join(5)
        self.assertEqual(self.events[0]["event"], "url")
        self.assertEqual(self.events[0]["expires_in"], 0)
        self.assertEqual(exchange.call_args.args[1], "4/0good")
        self.assertEqual(exchange.call_args.args[3], code_signin.REDIRECT_URI)
        self.assertEqual(self.saved, [["1//refresh"]])
        added = out["added"]
        self.assertEqual((added.email, added.is_new), ("new@gmail.com", True))  # type: ignore[attr-defined]

    def test_a_rejected_code_keeps_the_attempt_going(self) -> None:
        answers = [google_api.AuthCodeRejectedError("invalid_grant"), "1//refresh"]
        with mock.patch.object(google_api, "exchange_authorization_code", side_effect=answers):
            thread, out = self._run(self._signin())
            self._send(cmd="code", value="4/0used")
            self._send(cmd="code", value="4/0fresh")
            thread.join(5)
        kinds = [event["event"] for event in self.events]
        self.assertEqual(kinds, ["url", "rejected"])
        self.assertIn("added", out)

    def test_network_trouble_is_a_rejection_too(self) -> None:
        with mock.patch.object(
            google_api,
            "exchange_authorization_code",
            side_effect=google_api.GoogleNetworkError("down"),
        ):
            thread, out = self._run(self._signin())
            self._send(cmd="code", value="4/0x")
            self._send(cmd="cancel")
            thread.join(5)
        self.assertEqual([e["event"] for e in self.events], ["url", "rejected"])
        self.assertIsInstance(out["error"], AddAccountCancelledError)

    def test_waits_until_cancelled_or_the_app_goes_away(self) -> None:
        thread, out = self._run(self._signin())
        thread.join(0.5)
        self.assertTrue(thread.is_alive())  # no deadline
        os.close(self.write)  # the app is gone: end of input means cancel
        thread.join(5)
        self.assertIsInstance(out["error"], AddAccountCancelledError)

    def test_a_save_failure_ends_the_attempt_with_the_reason(self) -> None:
        def failing(_t: list[str], _s: object, _f: Path) -> list[ImportOutcome]:
            return [ImportOutcome("…abc", error="Google 没有返回这个令牌所属的邮箱")]

        signin = self._signin()
        signin._save_tokens = failing  # type: ignore[assignment]
        with mock.patch.object(
            google_api, "exchange_authorization_code", return_value="1//refresh"
        ):
            thread, out = self._run(signin)
            self._send(cmd="code", value="4/0good")
            thread.join(5)
        self.assertIsInstance(out["error"], AddAccountError)
        self.assertIn("邮箱", str(out["error"]))


class ExchangeTests(unittest.TestCase):
    def _reply(self, status: int, payload: dict[str, object]) -> google_api.HttpReply:
        return google_api.HttpReply(status, json.dumps(payload).encode())

    def test_tries_the_next_secret_when_the_client_is_refused(self) -> None:
        transport = mock.Mock()
        transport.post.side_effect = [
            self._reply(401, {"error": "invalid_client"}),
            self._reply(200, {"refresh_token": "1//rt", "access_token": "ya29"}),
        ]
        # tests/__init__.py sets an override secret, which is never remembered: drop it here.
        env = {k: v for k, v in os.environ.items() if k != "AGY_OAUTH_CLIENT_SECRET"}
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(google_api, "_secret_candidates", return_value=["s1", "s2"]),
            mock.patch.object(google_api, "_remember_secret") as remember,
            mock.patch.object(google_api, "_remembered_secret", return_value=""),
        ):
            token = google_api.exchange_authorization_code(transport, "4/0c", "v", "https://cb")
        self.assertEqual(token, "1//rt")
        form = urllib.parse.parse_qs(transport.post.call_args.args[1].decode())
        self.assertEqual(form["grant_type"], ["authorization_code"])
        self.assertEqual(form["code_verifier"], ["v"])
        self.assertEqual(form["client_secret"], ["s2"])
        remember.assert_called_once()

    def test_invalid_grant_means_the_code_was_rejected(self) -> None:
        transport = mock.Mock()
        transport.post.return_value = self._reply(400, {"error": "invalid_grant"})
        with (
            mock.patch.object(google_api, "_secret_candidates", return_value=["s1"]),
            self.assertRaises(google_api.AuthCodeRejectedError),
        ):
            google_api.exchange_authorization_code(transport, "4/0c", "v", "https://cb")


if __name__ == "__main__":
    unittest.main()
