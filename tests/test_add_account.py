"""Adding an account against a fake agy that prints agy's sign-in prompt on an empty slot."""

from __future__ import annotations

import contextlib
import json
import os
import threading
import time
import unittest
from collections.abc import Callable, Mapping
from unittest import mock

from agylib import probe
from agylib.accounts import (
    SLOT_ACCOUNT,
    SLOT_SERVICE,
    AccountError,
    AccountStore,
    load_accounts,
    parse_login,
)
from agylib.add_account import (
    ATTEMPT_SECONDS,
    AccountAdder,
    AddAccountCancelledError,
    AddAccountError,
    Added,
    recover_slot,
)
from tests.support import ACCOUNTS, FAKE_AGY, FileKeychain, make_token, process_exists, write_plan
from tests.tmpdir import TempDirTestCase

A, B, _C = ACCOUNTS
NEW = "new@x.com"
Event = Mapping[str, object]


class AddAccountTest(TempDirTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.keychain = FileKeychain(self.tmp / "keychain.json")
        self.keychain.seed([A, B], live=A)
        self.store = AccountStore(self.keychain, self.tmp / "slot.lock")
        self.accounts_file = self.tmp / "accounts.txt"
        self.accounts_file.write_text(f"{A}\n{B}\n", encoding="utf-8")
        self.owner_file = self.tmp / "slot-owner"
        self.events: list[Event] = []
        self.commands_in, self.commands_out = os.pipe()
        self.addCleanup(self._close_quietly, self.commands_in)
        self.addCleanup(self._close_quietly, self.commands_out)
        for patch in (
            mock.patch.object(probe, "QUOTA_GEMINI_DIR", self.tmp / "gemini"),
            mock.patch.object(probe, "REAL_GEMINI_DIR", self.tmp / "real-gemini"),
            mock.patch.object(probe, "PROBE_BIN_DIR", self.tmp / "bin"),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.original = self.store.slot_raw()

    @staticmethod
    def _close_quietly(fd: int) -> None:
        with contextlib.suppress(OSError):
            os.close(fd)

    def send(self, **command: str) -> None:
        os.write(self.commands_out, json.dumps(command).encode() + b"\n")

    def run_adder(
        self,
        step: Mapping[str, object],
        on_event: Callable[[Event], None] | None = None,
        attempt_seconds: float = 15.0,
    ) -> Added:
        plan = write_plan(self.tmp, [dict(step)])

        def emit(event: Event) -> None:
            self.events.append(event)
            if on_event is not None:
                on_event(event)

        adder = AccountAdder(
            self.store,
            emit,
            self.commands_in,
            agy_bin=FAKE_AGY,
            gemini_dir=self.tmp / "gemini",
            accounts_file=self.accounts_file,
            owner_file=self.owner_file,
            attempt_seconds=attempt_seconds,
            lock_timeout=5.0,
        )
        with mock.patch.dict(os.environ, {"FAKE_AGY_PLAN": str(plan)}):
            return adder.run()

    def assert_slot_untouched(self) -> None:
        self.assertEqual(self.store.slot_raw(), self.original)
        self.assertFalse(self.owner_file.exists())

    def kinds(self) -> list[object]:
        return [event["event"] for event in self.events]

    def test_pasting_the_code_adds_the_account_and_restores_the_slot(self) -> None:
        def on_event(event: Event) -> None:
            if event["event"] == "url":
                self.send(cmd="code", value="  GOOD-CODE  ")

        step = {"login_email": NEW, "login_code": "GOOD-CODE"}
        added = self.run_adder(step, on_event)
        self.assertEqual(added, Added(NEW, True, "consumer"))
        self.assertEqual(self.kinds(), ["url"])
        self.assertTrue(str(self.events[0]["url"]).startswith("https://accounts.google.com/"))
        expires_in = self.events[0]["expires_in"]
        assert isinstance(expires_in, int)
        self.assertTrue(0 < expires_in <= 30, expires_in)
        self.assertEqual(load_accounts(self.accounts_file), [A, B, NEW])
        backup = self.store.backup_raw(NEW)
        assert backup is not None
        self.assertEqual(parse_login(backup).email, NEW)
        self.assert_slot_untouched()

    def test_the_time_offered_is_what_agy_itself_waits_for_the_sign_in(self) -> None:
        # agy prints "timeout 60s" under the link; the attempt's longer budget also covers start-up.
        def on_event(event: Event) -> None:
            if event["event"] == "url":
                self.send(cmd="code", value="GOOD-CODE")

        step = {"login_email": NEW, "login_code": "GOOD-CODE"}
        self.run_adder(step, on_event, attempt_seconds=ATTEMPT_SECONDS)
        self.assertEqual(self.events[0]["expires_in"], 60)

    def test_a_login_completed_in_the_browser_needs_no_code(self) -> None:
        added = self.run_adder({"login_email": NEW, "login_auto_after": 0.5})
        self.assertEqual(added.email, NEW)
        self.assert_slot_untouched()

    def test_signing_in_again_renews_the_stored_login(self) -> None:
        before = self.store.backup_raw(B)
        added = self.run_adder({"login_email": B, "login_auto_after": 0.2})
        self.assertEqual((added.email, added.is_new), (B, False))
        self.assertNotEqual(self.store.backup_raw(B), before)
        self.assertEqual(load_accounts(self.accounts_file), [A, B])
        self.assert_slot_untouched()

    def test_agy_rejecting_the_code_ends_the_attempt_with_the_slot_intact(self) -> None:
        def on_event(event: Event) -> None:
            if event["event"] == "url":
                self.send(cmd="code", value="WRONG")

        with self.assertRaisesRegex(AddAccountError, "没有完成"):
            self.run_adder({"login_email": NEW, "login_code": "GOOD"}, on_event)
        self.assertEqual(load_accounts(self.accounts_file), [A, B])
        self.assert_slot_untouched()

    def test_cancelling_stops_agy_and_restores_the_slot(self) -> None:
        def on_event(event: Event) -> None:
            if event["event"] == "url":
                self.send(cmd="cancel")

        with self.assertRaises(AddAccountCancelledError):
            self.run_adder({"login_email": NEW, "login_code": "GOOD"}, on_event)
        self.assert_slot_untouched()
        pid = int(json.loads((self.tmp / "record.jsonl").read_text().splitlines()[0])["pid"])
        deadline = time.monotonic() + 5
        while process_exists(pid) and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertFalse(process_exists(pid))

    def test_the_app_going_away_counts_as_cancelling(self) -> None:
        os.close(self.commands_out)
        with self.assertRaises(AddAccountCancelledError):
            self.run_adder({"login_email": NEW, "login_code": "GOOD"})
        self.assert_slot_untouched()

    def test_a_login_that_a_running_session_wrote_back_is_not_taken_for_a_new_one(self) -> None:
        with self.assertRaisesRegex(AddAccountError, "打断"):
            self.run_adder({"adopt_email": B})
        self.assertEqual(load_accounts(self.accounts_file), [A, B])
        self.assert_slot_untouched()

    def test_no_login_in_time_ends_the_attempt(self) -> None:
        with self.assertRaisesRegex(AddAccountError, "超时"):
            self.run_adder({"login_email": NEW, "login_code": "GOOD"}, attempt_seconds=1.0)
        self.assert_slot_untouched()

    def test_the_slot_is_empty_and_locked_while_agy_waits(self) -> None:
        seen: dict[str, object] = {}

        def on_event(event: Event) -> None:
            if event["event"] == "url":
                seen["slot"] = self.keychain.read(SLOT_SERVICE, SLOT_ACCOUNT)
                seen["lock_free"] = self._lock_is_free()
                self.send(cmd="cancel")

        with self.assertRaises(AddAccountCancelledError):
            self.run_adder({"login_email": NEW, "login_code": "GOOD"}, on_event)
        self.assertEqual(seen, {"slot": None, "lock_free": False})

    def _lock_is_free(self) -> bool:
        try:
            with AccountStore(self.keychain, self.tmp / "slot.lock").locked(timeout=0.2):
                return True
        except AccountError:
            return False

    def test_a_busy_slot_is_announced_and_waited_for(self) -> None:
        other = AccountStore(self.keychain, self.tmp / "slot.lock")
        started = threading.Event()

        def hold() -> None:
            with other.locked():
                started.set()
                time.sleep(0.6)

        holder = threading.Thread(target=hold)
        holder.start()
        self.addCleanup(holder.join)
        started.wait(5)
        added = self.run_adder({"login_email": NEW, "login_auto_after": 0.1})
        self.assertEqual(self.kinds()[0], "waiting")
        self.assertEqual(added.email, NEW)

    def test_without_a_previous_login_the_new_one_stays_in_the_slot(self) -> None:
        self.keychain.delete(SLOT_SERVICE, SLOT_ACCOUNT)
        self.original = None
        self.run_adder({"login_email": NEW, "login_auto_after": 0.1})
        slot = self.store.slot_raw()
        assert slot is not None
        self.assertEqual(parse_login(slot).email, NEW)


class RecoverSlotTest(TempDirTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.keychain = FileKeychain(self.tmp / "keychain.json")
        self.keychain.seed([A, B], live=A)
        self.store = AccountStore(self.keychain, self.tmp / "slot.lock")
        self.owner_file = self.tmp / "slot-owner"

    def test_an_emptied_slot_gets_the_remembered_login_back(self) -> None:
        self.owner_file.write_text(B, encoding="utf-8")
        self.keychain.delete(SLOT_SERVICE, SLOT_ACCOUNT)
        self.assertTrue(recover_slot(self.store, self.owner_file))
        self.assertEqual(self.store.current_email(), B)
        self.assertFalse(self.owner_file.exists())

    def test_a_slot_that_has_a_login_again_is_left_alone(self) -> None:
        self.owner_file.write_text(B, encoding="utf-8")
        self.assertFalse(recover_slot(self.store, self.owner_file))
        self.assertEqual(self.store.current_email(), A)
        self.assertFalse(self.owner_file.exists())

    def test_nothing_remembered_means_nothing_to_do(self) -> None:
        self.keychain.delete(SLOT_SERVICE, SLOT_ACCOUNT)
        self.assertFalse(recover_slot(self.store, self.owner_file))
        self.assertIsNone(self.store.slot_raw())

    def test_waits_for_an_attempt_that_is_still_running(self) -> None:
        self.owner_file.write_text(B, encoding="utf-8")
        self.keychain.delete(SLOT_SERVICE, SLOT_ACCOUNT)
        results: list[bool] = []
        holder = AccountStore(self.keychain, self.tmp / "slot.lock")
        with holder.locked():
            thread = threading.Thread(
                target=lambda: results.append(recover_slot(self.store, self.owner_file))
            )
            thread.start()
            time.sleep(0.4)
            self.assertEqual(results, [])
            # The attempt finishes: it puts its own login back and drops the marker.
            holder.write_slot(make_token(A))
            self.owner_file.unlink()
        thread.join(5)
        self.assertEqual(results, [False])
        self.assertEqual(self.store.current_email(), A)


if __name__ == "__main__":
    unittest.main()
