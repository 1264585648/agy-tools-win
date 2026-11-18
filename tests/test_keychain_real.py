"""MacKeychain against the real `security` tool, on a throwaway keychain file.

The user's own keychain is never touched: every call targets a keychain created
(and deleted) inside a temporary directory.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from agylib.accounts import AccountError, AccountStore, MacKeychain
from tests.support import make_token

PASSWORD = "agy-tools-test"


@unittest.skipUnless(sys.platform == "darwin", "needs the macOS `security` tool")
class RealKeychainTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "test.keychain-db"
        subprocess.run(
            ["security", "create-keychain", "-p", PASSWORD, str(self.path)],
            check=True,
            capture_output=True,
        )
        self.addCleanup(
            subprocess.run,
            ["security", "delete-keychain", str(self.path)],
            capture_output=True,
            check=False,
        )
        self.keychain = MacKeychain(self.path)

    def test_missing_item_reads_as_none(self) -> None:
        self.assertIsNone(self.keychain.read("svc", "acct"))

    def test_write_read_update_round_trip(self) -> None:
        first = make_token("a@x.com", access="a" * 300)
        self.keychain.write("svc", "acct", first)
        self.assertEqual(self.keychain.read("svc", "acct"), first)
        second = make_token("b@x.com", access="b" * 300)
        self.keychain.write("svc", "acct", second)
        self.assertEqual(self.keychain.read("svc", "acct"), second)

    def test_delete_removes_the_item_and_tolerates_a_missing_one(self) -> None:
        self.keychain.write("svc", "gone", make_token("a@x.com"))
        self.keychain.delete("svc", "gone")
        self.assertIsNone(self.keychain.read("svc", "gone"))
        self.keychain.delete("svc", "gone")

    def test_secret_longer_than_real_ones_still_round_trips(self) -> None:
        secret = make_token("a@x.com", access="z" * 1800)
        self.keychain.write("svc", "long", secret)
        self.assertEqual(self.keychain.read("svc", "long"), secret)

    def test_store_switches_and_verifies_through_the_real_tool(self) -> None:
        store = AccountStore(self.keychain, Path(self._tmp.name) / "slot.lock")
        self.keychain.write("gemini-agy-backup", "b@x.com", make_token("b@x.com"))
        self.keychain.write("gemini", "antigravity", make_token("a@x.com"))
        with store.locked():
            store.activate("b@x.com")
        self.assertEqual(store.current_email(), "b@x.com")

    def test_oversized_secret_fails_loudly_and_keeps_the_old_value(self) -> None:
        original = make_token("a@x.com")
        self.keychain.write("svc", "big", original)
        with self.assertRaises(AccountError):
            self.keychain.write("svc", "big", "go-keyring-base64:" + "A" * 9000)
        self.assertEqual(self.keychain.read("svc", "big"), original)


if __name__ == "__main__":
    unittest.main()
