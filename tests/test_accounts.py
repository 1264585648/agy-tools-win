"""Login parsing, the slot/backups store, and the cross-process slot lock."""

from __future__ import annotations

import threading
import time
import unittest

from agylib.accounts import (
    BACKUP_SERVICE,
    SLOT_ACCOUNT,
    SLOT_SERVICE,
    AccountError,
    AccountStore,
    load_rotation_pool,
    parse_login,
)
from agylib.osapi.credstore import MemoryKeychain
from tests.helpers import make_login, temp_dir


class ParseLoginTest(unittest.TestCase):
    def test_plain_json_as_stored_on_windows(self) -> None:
        login = parse_login(make_login("a@x.com", "rt1"))
        self.assertEqual(
            (login.email, login.auth_method, login.refresh_token), ("a@x.com", "consumer", "rt1")
        )

    def test_go_keyring_base64_as_stored_on_macos(self) -> None:
        login = parse_login(make_login("b@x.com", "rt2", keyring_prefix=True))
        self.assertEqual((login.email, login.refresh_token), ("b@x.com", "rt2"))

    def test_missing_email_reads_as_unknown(self) -> None:
        self.assertEqual(parse_login('{"token": {}}').email, "unknown")

    def test_damaged_values_raise_a_user_facing_error(self) -> None:
        for raw in ("{not json", "go-keyring-base64:@@@", "[1, 2]"):
            with self.subTest(raw=raw), self.assertRaises(AccountError):
                parse_login(raw)


class StoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = temp_dir(self)
        self.keychain = MemoryKeychain(
            {
                (SLOT_SERVICE, SLOT_ACCOUNT): make_login("a@x.com"),
                (BACKUP_SERVICE, "b@x.com"): make_login("b@x.com"),
            }
        )
        self.store = AccountStore(self.keychain, self.tmp / "slot.lock")

    def test_writes_require_the_lock(self) -> None:
        with self.assertRaises(RuntimeError):
            self.store.write_slot(make_login("b@x.com"))
        with self.assertRaises(RuntimeError):
            self.store.clear_slot()

    def test_activate_swaps_the_backup_into_the_slot(self) -> None:
        with self.store.locked():
            self.store.activate("b@x.com")
        self.assertEqual(self.store.current_email(), "b@x.com")

    def test_activate_without_backup_says_what_to_do(self) -> None:
        with self.store.locked(), self.assertRaises(AccountError) as caught:
            self.store.activate("nobody@x.com")
        self.assertIn("重新登录", str(caught.exception))

    def test_clear_slot_signs_agy_out(self) -> None:
        with self.store.locked():
            self.store.clear_slot()
        self.assertIsNone(self.store.current_email())

    def test_nested_locking_is_a_no_op(self) -> None:
        with self.store.locked(), self.store.locked():
            self.store.activate("b@x.com")


class LockTest(unittest.TestCase):
    def setUp(self) -> None:
        self.lock = temp_dir(self) / "slot.lock"

    def _store(self) -> AccountStore:
        return AccountStore(MemoryKeychain(), self.lock)

    def test_second_holder_times_out_while_the_first_holds(self) -> None:
        with (
            self._store().locked(),
            self.assertRaises(AccountError),
            self._store().locked(timeout=0.3),
        ):
            pass

    def test_waiter_gets_the_lock_when_released_and_is_told_it_waits(self) -> None:
        holder = self._store()
        waits: list[str] = []
        released = threading.Event()

        def hold() -> None:
            with holder.locked():
                released.wait(5)

        thread = threading.Thread(target=hold)
        thread.start()
        time.sleep(0.2)
        threading.Timer(0.3, released.set).start()
        with self._store().locked(timeout=5, on_wait=lambda: waits.append("w")):
            pass
        thread.join()
        self.assertEqual(waits, ["w"])

    def test_background_work_yields_to_a_queued_interactive_caller(self) -> None:
        holder, interactive = self._store(), self._store()
        got_it = threading.Event()

        def wait_interactively() -> None:
            with interactive.locked(timeout=5):
                got_it.set()

        with holder.locked():
            thread = threading.Thread(target=wait_interactively)
            thread.start()
            deadline = time.monotonic() + 3
            while not self._store().contended() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(self._store().contended())
        thread.join()
        self.assertTrue(got_it.is_set())
        # Nobody queued any more: background work may proceed.
        self.assertFalse(self._store().contended())
        with self._store().locked(timeout=1, background=True):
            pass


class RotationPoolTest(unittest.TestCase):
    def test_manual_only_accounts_are_left_out_of_rotation(self) -> None:
        tmp = temp_dir(self)
        (tmp / "accounts.txt").write_text("a@x.com\n\nb@x.com\nc@x.com\n", encoding="utf-8")
        (tmp / "manual.txt").write_text("b@x.com\n", encoding="utf-8")
        pool = load_rotation_pool(tmp / "accounts.txt", tmp / "manual.txt")
        self.assertEqual(pool.accounts, ["a@x.com", "c@x.com"])
        self.assertEqual(pool.manual_only, frozenset({"b@x.com"}))


if __name__ == "__main__":
    unittest.main()
