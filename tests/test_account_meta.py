"""Account tags and notes: cleaning, saving, forgetting, and the agy-core commands."""

from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest import mock

from agylib import account_meta, cli_core, file_mutex
from agylib.accounts import BACKUP_SERVICE, AccountStore, load_accounts
from agylib.osapi.credstore import MemoryKeychain
from tests.helpers import make_login, temp_dir


class MetaTest(unittest.TestCase):
    def setUp(self) -> None:
        self.path = temp_dir(self) / "meta.json"

    def test_saves_cleaned_tags_and_note(self) -> None:
        meta = account_meta.set_meta(
            "a@x.com", [" 主力 ", "主力", "", "备用  号"], "  在用 ", self.path, country=" us "
        )
        self.assertEqual(meta.tags, ("主力", "备用 号"))
        self.assertEqual(meta.note, "在用")
        self.assertEqual(meta.country, "US")
        self.assertEqual(account_meta.load_meta(self.path)["a@x.com"], meta)

    def test_clearing_everything_drops_the_entry(self) -> None:
        account_meta.set_meta("a@x.com", ["x"], "", self.path)
        account_meta.set_meta("a@x.com", [], "", self.path)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {})

    def test_refuses_too_many_or_too_long(self) -> None:
        with self.assertRaises(account_meta.MetaError):
            account_meta.set_meta("a@x.com", [f"t{i}" for i in range(9)], "", self.path)
        with self.assertRaises(account_meta.MetaError):
            account_meta.set_meta("a@x.com", ["x" * 25], "", self.path)
        with self.assertRaises(account_meta.MetaError):
            account_meta.set_meta("a@x.com", [], "x" * 201, self.path)

    def test_forgets_removed_accounts(self) -> None:
        account_meta.set_meta("a@x.com", ["x"], "", self.path)
        account_meta.set_meta("b@x.com", ["y"], "", self.path)
        account_meta.forget_meta(["a@x.com"], self.path)
        self.assertEqual(list(account_meta.load_meta(self.path)), ["b@x.com"])

    def test_a_damaged_file_reads_as_no_notes(self) -> None:
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(account_meta.load_meta(self.path), {})


class MutexTest(unittest.TestCase):
    def test_a_held_lock_times_out_for_the_second_holder(self) -> None:
        lock = temp_dir(self) / "x.lock"
        with (
            file_mutex.held(lock, timeout=1.0),
            self.assertRaises(file_mutex.MutexTimeoutError),
            file_mutex.held(lock, timeout=0.2),
        ):
            pass
        with file_mutex.held(lock, timeout=0.2):
            pass


class CommandTest(unittest.TestCase):
    def setUp(self) -> None:
        root = temp_dir(self)
        keychain = MemoryKeychain()
        for email in ("a@x.com", "b@x.com", "c@x.com"):
            keychain.write(BACKUP_SERVICE, email, make_login(email))
        self.accounts_file = root / "accounts"
        self.accounts_file.write_text("a@x.com\nb@x.com\nc@x.com\n", encoding="utf-8")
        self.env = cli_core.Environment(
            store=AccountStore(keychain, root / "lock"),
            accounts_file=self.accounts_file,
            manual_only_file=root / "manual",
            journal_file=root / "journal",
            meta_file=root / "meta.json",
        )

    def run_core(self, argv: list[str], stdin: str = "") -> dict[str, object]:
        out = io.StringIO()
        with redirect_stdout(out), mock.patch("sys.stdin", io.StringIO(stdin)):
            cli_core.main(argv, self.env)
        return json.loads(out.getvalue().splitlines()[-1])

    def test_set_meta_then_remove_several_at_once(self) -> None:
        saved = self.run_core(
            ["set-meta"], json.dumps({"email": "a@x.com", "tags": ["主力"], "note": "n"})
        )
        self.assertEqual(saved, {"email": "a@x.com", "tags": ["主力"], "note": "n"})

        answer = self.run_core(["remove", "--", "a@x.com", "c@x.com"])
        self.assertEqual(answer["removed"], ["a@x.com", "c@x.com"])
        self.assertEqual(load_accounts(self.accounts_file), ["b@x.com"])
        self.assertEqual(account_meta.load_meta(self.env.meta_file), {})
        self.assertIsNone(self.env.store.backup_raw("a@x.com"))

    def test_a_failed_removal_still_forgets_what_was_removed(self) -> None:
        account_meta.set_meta("a@x.com", ["x"], "", self.env.meta_file)
        account_meta.set_meta("b@x.com", ["y"], "", self.env.meta_file)
        real = self.env.store.delete_backup

        def flaky(email: str) -> None:
            if email == "b@x.com":
                raise OSError("credential store busy")
            real(email)

        with (
            mock.patch.object(self.env.store, "delete_backup", side_effect=flaky),
            self.assertRaises(OSError),
        ):
            cli_core.main(["remove", "--", "a@x.com", "b@x.com"], self.env)
        self.assertEqual(list(account_meta.load_meta(self.env.meta_file)), ["b@x.com"])

    def test_launch_waits_for_another_switch_then_gives_up(self) -> None:
        lock = self.env.meta_file.with_name("switch.lock")
        env = cli_core.Environment(**{**self.env.__dict__, "switch_lock": lock})
        out = io.StringIO()
        with (
            file_mutex.held(lock, timeout=1.0),
            mock.patch.object(cli_core, "_SWITCH_WAIT_SECONDS", 0.2),
            mock.patch.object(cli_core.ide, "open_client") as open_client,
            redirect_stdout(out),
        ):
            code = cli_core.main(["launch", "--target", "classic", "--account=a@x.com"], env)
        self.assertEqual(code, 1)
        open_client.assert_not_called()
        self.assertIn("另一个切换正在进行", out.getvalue())

    def test_set_meta_refuses_an_unknown_account(self) -> None:
        answer = self.run_core(["set-meta"], json.dumps({"email": "ghost@x.com", "tags": []}))
        self.assertIn("error", answer)

    def test_set_meta_reports_bad_input(self) -> None:
        answer = self.run_core(["set-meta"], json.dumps({"email": "a@x.com", "tags": ["x" * 30]}))
        self.assertEqual(answer["error"], "标签最长 24 个字")


if __name__ == "__main__":
    unittest.main()
