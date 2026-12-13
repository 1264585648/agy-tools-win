"""End-to-end flows against the fake agy: adding an account, and a supervised handoff."""

from __future__ import annotations

import contextlib
import io
import json
import os
import threading
import time
import unittest
from collections.abc import Mapping, Sequence
from unittest import mock

from agylib.accounts import SLOT_ACCOUNT, SLOT_SERVICE, AccountStore
from agylib.add_account import (
    AccountAdder,
    AddAccountCancelledError,
    AddAccountError,
    sign_in_url,
)
from agylib.catalog import ModelCatalog
from agylib.journal import Journal
from agylib.osapi.credstore import MemoryKeychain
from agylib.selection import Choice
from agylib.supervisor import Supervisor
from agylib.supervisor_settings import Settings
from tests.fake_agy import CONVERSATION
from tests.helpers import FAKE_AGY, FileKeychain, make_login, temp_dir

SIGN_IN = "https://accounts.google.com/o/oauth2/auth?client_id=1&state=2"
FAST = Settings(
    fast_fail_seconds=30.0,
    credential_grace_seconds=0.1,
    terminate_timeout_seconds=3.0,
    poll_interval_seconds=0.05,
    lock_timeout_seconds=5.0,
    barrier_timeout_seconds=5.0,
    give_up_cooldown_seconds=30.0,
)


class SignInUrlTest(unittest.TestCase):
    def test_printed_link_wins_and_needs_its_line_end(self) -> None:
        self.assertEqual(sign_in_url(f"\x1b[1mOpen {SIGN_IN}\n", None), SIGN_IN)
        self.assertEqual(sign_in_url(f"Open {SIGN_IN}", None), "")
        self.assertEqual(sign_in_url("", SIGN_IN), SIGN_IN)
        # Windows pseudo console: the next line starts with cursor positioning, no newline.
        conpty = f"\x1b[2J\x1b[HLog in:\r\n  {SIGN_IN}\x1b[4;1HWaiting for authentication\r\n"
        self.assertEqual(sign_in_url(conpty, None), SIGN_IN)


class AddAccountTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = temp_dir(self)
        self.keychain = MemoryKeychain({(SLOT_SERVICE, SLOT_ACCOUNT): make_login("old@x.com")})
        self.store = AccountStore(self.keychain, self.tmp / "slot.lock")
        self.events: list[Mapping[str, object]] = []
        read_fd, self.command_w = os.pipe()
        self.addCleanup(os.close, read_fd)
        self.addCleanup(lambda: contextlib.suppress(OSError) and os.close(self.command_w))
        plan = self.tmp / "plan.json"
        plan.write_text(
            json.dumps(
                {
                    "record": str(self.tmp / "record.jsonl"),
                    "keychain": str(self.tmp / "none.json"),
                    "launches": [{"print": f"Sign in at\n{SIGN_IN}\n", "sleep": 20}],
                }
            ),
            encoding="utf-8",
        )
        patch = mock.patch.dict(os.environ, {"FAKE_AGY_PLAN": str(plan)})
        patch.start()
        self.addCleanup(patch.stop)
        self.adder = AccountAdder(
            self.store,
            self.events.append,
            read_fd,
            agy_bin=FAKE_AGY,
            gemini_dir=self.tmp / "gemini",
            accounts_file=self.tmp / "accounts.txt",
            owner_file=self.tmp / "owner",
            attempt_seconds=15,
            lock_timeout=5,
        )

    def _when_url_shown(self, action: object) -> None:
        def watch() -> None:
            deadline = time.monotonic() + 10
            while not self.events and time.monotonic() < deadline:
                time.sleep(0.05)
            action()  # type: ignore[operator]

        threading.Thread(target=watch, daemon=True).start()

    def test_new_login_is_saved_and_the_old_one_handed_back(self) -> None:
        # What agy does once the browser sign-in completes: write the new login into the slot.
        self._when_url_shown(
            lambda: self.keychain.write(SLOT_SERVICE, SLOT_ACCOUNT, make_login("new@x.com"))
        )
        with mock.patch("agylib.add_account.prepare_quota_dir"):
            added = self.adder.run()
        self.assertEqual((added.email, added.is_new), ("new@x.com", True))
        self.assertEqual(self.events[0]["url"], SIGN_IN)
        self.assertEqual(self.store.current_email(), "old@x.com")
        self.assertIsNotNone(self.store.backup_raw("new@x.com"))
        self.assertEqual((self.tmp / "accounts.txt").read_text(encoding="utf-8"), "new@x.com\n")
        self.assertFalse((self.tmp / "owner").exists())

    def test_cancel_stops_the_attempt_and_restores_the_slot(self) -> None:
        self._when_url_shown(lambda: os.write(self.command_w, b'{"cmd": "cancel"}\n'))
        with (
            mock.patch("agylib.add_account.prepare_quota_dir"),
            self.assertRaises(AddAccountCancelledError),
        ):
            self.adder.run()
        self.assertEqual(self.store.current_email(), "old@x.com")

    def test_a_written_back_old_login_is_not_taken_for_a_new_account(self) -> None:
        self._when_url_shown(
            lambda: self.keychain.write(SLOT_SERVICE, SLOT_ACCOUNT, make_login("old@x.com"))
        )
        with (
            mock.patch("agylib.add_account.prepare_quota_dir"),
            self.assertRaises(AddAccountError) as caught,
        ):
            self.adder.run()
        self.assertIn("打断", str(caught.exception))


class SupervisorHandoffTest(unittest.TestCase):
    def _run(
        self, launches: list[dict[str, object]], picks: Sequence[Choice | None]
    ) -> tuple[int, list[dict[str, object]], AccountStore]:
        tmp = temp_dir(self)
        keychain = FileKeychain(tmp / "keychain.json")
        keychain.seed(["a@x.com", "b@x.com"], live="a@x.com")
        store = AccountStore(keychain, tmp / "slot.lock")
        record = tmp / "record.jsonl"
        plan = tmp / "plan.json"
        plan.write_text(
            json.dumps(
                {"record": str(record), "keychain": str(keychain.path), "launches": launches}
            ),
            encoding="utf-8",
        )
        queue = list(picks)

        def pick(store: AccountStore, *_: object) -> Choice | None:
            return queue.pop(0) if queue else None

        supervisor = Supervisor(
            agy_bin=FAKE_AGY,
            store=store,
            pool=lambda: ["a@x.com", "b@x.com"],
            pick=pick,
            catalog=ModelCatalog,
            journal=Journal(tmp / "journal.log", lambda _m: None),
            events_dir=tmp / "events",
            settings=FAST,
            say=lambda _line: None,
        )
        with (
            mock.patch.dict(os.environ, {"FAKE_AGY_PLAN": str(plan)}),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            code = supervisor.run([])
        rows = [json.loads(line) for line in record.read_text(encoding="utf-8").splitlines()]
        return code, rows, store

    def test_quota_exhaustion_switches_account_and_resumes_the_conversation(self) -> None:
        code, launches, store = self._run(
            [{"quota": True}, {"exit_code": 0}], [Choice("b@x.com", 90)]
        )
        self.assertEqual(code, 0)
        self.assertEqual([row["slot"] for row in launches], ["a@x.com", "b@x.com"])
        self.assertIn(f"--conversation={CONVERSATION}", launches[1]["argv"])
        self.assertEqual(store.current_email(), "b@x.com")

    def test_agy_exit_status_passes_through(self) -> None:
        code, launches, _store = self._run([{"exit_code": 3}], [])
        self.assertEqual((code, len(launches)), (3, 1))


if __name__ == "__main__":
    unittest.main()
