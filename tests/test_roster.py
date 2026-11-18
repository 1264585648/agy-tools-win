"""Editing the account list and the rotation membership."""

from __future__ import annotations

import unittest

from agylib.accounts import load_accounts, load_rotation_pool
from agylib.roster import add_account, remove_account, set_rotation
from tests.support import ACCOUNTS
from tests.tmpdir import TempDirTestCase

A, B, C = ACCOUNTS


class RosterTest(TempDirTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.accounts = self.tmp / "sub" / "accounts.txt"
        self.manual = self.tmp / "sub" / "manual-only.txt"

    def test_adding_creates_the_file_and_appends_in_order(self) -> None:
        self.assertTrue(add_account(A, self.accounts))
        self.assertTrue(add_account(B, self.accounts))
        self.assertEqual(load_accounts(self.accounts), [A, B])

    def test_adding_a_listed_account_changes_nothing(self) -> None:
        add_account(A, self.accounts)
        self.assertFalse(add_account(A, self.accounts))
        self.assertEqual(load_accounts(self.accounts), [A])

    def test_removing_drops_the_account_from_both_lists(self) -> None:
        for email in (A, B, C):
            add_account(email, self.accounts)
        set_rotation(B, False, self.manual)
        remove_account(B, self.accounts, self.manual)
        self.assertEqual(load_accounts(self.accounts), [A, C])
        self.assertEqual(load_accounts(self.manual), [])

    def test_removing_an_unknown_account_is_fine(self) -> None:
        add_account(A, self.accounts)
        remove_account(B, self.accounts, self.manual)
        self.assertEqual(load_accounts(self.accounts), [A])

    def test_rotation_membership_follows_the_manual_only_list(self) -> None:
        for email in ACCOUNTS:
            add_account(email, self.accounts)
        set_rotation(B, False, self.manual)
        set_rotation(B, False, self.manual)
        self.assertEqual(load_rotation_pool(self.accounts, self.manual).accounts, [A, C])
        set_rotation(B, True, self.manual)
        set_rotation(B, True, self.manual)
        self.assertEqual(load_rotation_pool(self.accounts, self.manual).accounts, ACCOUNTS)


if __name__ == "__main__":
    unittest.main()
