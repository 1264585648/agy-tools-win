"""agy-core commands, run in-process against a scratch environment and a fake keychain."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import unittest
from collections.abc import Mapping
from functools import partial
from pathlib import Path
from unittest import mock

from agylib import cli_core, hooks, models, refresh
from agylib.accounts import AccountError, AccountStore, load_accounts
from agylib.cli_core import Environment
from agylib.models import Model
from agylib.probe import AbortCheck, UsageResult
from agylib.quota import AccountQuota, Bucket
from agylib.supervisor import Supervisor
from agylib.usage_cache import UsageCache
from tests.scenario import quota_event
from tests.support import ACCOUNTS, FAKE_AGY, TEST_SETTINGS, FileKeychain, write_plan
from tests.tmpdir import TempDirTestCase

A, B, C = ACCOUNTS
GOOD = UsageResult(
    0, (Path(__file__).parent / "fixtures" / "usage_real.json").read_text(encoding="utf-8"), ""
)


class CoreCommandTest(TempDirTestCase):
    def setUp(self) -> None:
        super().setUp()
        keychain = FileKeychain(self.tmp / "keychain.json")
        keychain.seed(ACCOUNTS, live=A)
        self.keychain = keychain
        self.env = Environment(
            store=AccountStore(keychain, self.tmp / "slot.lock"),
            accounts_file=self.tmp / "accounts.txt",
            manual_only_file=self.tmp / "manual-only.txt",
            cache_path=self.tmp / "quota.json",
            models_cache=self.tmp / "models.json",
            owner_file=self.tmp / "slot-owner",
            agy_bin=FAKE_AGY,
            events_dir=self.tmp / "events",
            launch_log_dir=self.tmp / "launch-logs",
            journal_file=self.tmp / "journal.log",
            hooks_file=self.tmp / "hooks.json",
            hook_bin=self.tmp / "hook-bin",
        )
        self.env.accounts_file.write_text("".join(f"{email}\n" for email in ACCOUNTS))

    def run_command(self, *argv: str, stdin_fd: int | None = None) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            if stdin_fd is not None:
                reader = os.fdopen(os.dup(stdin_fd))
                stack.callback(reader.close)
                stack.enter_context(mock.patch.object(sys, "stdin", reader))
            code = cli_core.main(list(argv), self.env)
        return code, out.getvalue(), err.getvalue()

    def lines(self, text: str) -> list[dict[str, object]]:
        return [json.loads(line) for line in text.splitlines()]

    def result(self, *argv: str) -> dict[str, object]:
        code, out, _ = self.run_command(*argv)
        self.assertEqual(code, 0, out)
        (payload,) = self.lines(out)
        return payload


class AccountsCommandTest(CoreCommandTest):
    def accounts(self) -> list[Mapping[str, object]]:
        listed = self.result("accounts")["accounts"]
        assert isinstance(listed, list)
        return listed

    @staticmethod
    def quota_of(item: Mapping[str, object]) -> Mapping[str, object]:
        quota = item["quota"]
        assert isinstance(quota, dict)
        return quota

    def test_lists_accounts_with_login_type_rotation_and_the_live_slot(self) -> None:
        self.env.manual_only_file.write_text(f"{B}\n")
        payload = self.result("accounts")
        self.assertEqual(payload["slot_email"], A)
        listed = self.accounts()
        self.assertEqual([item["email"] for item in listed], ACCOUNTS)
        self.assertEqual([item["in_rotation"] for item in listed], [True, False, True])
        self.assertTrue(
            all(item["has_login"] and item["auth_method"] == "oauth" for item in listed)
        )
        self.assertEqual(listed[0]["quota"], {"state": "unknown"})

    def test_an_account_without_a_stored_login_is_flagged(self) -> None:
        self.keychain.delete("gemini-agy-backup", C)
        item = self.accounts()[2]
        self.assertEqual((item["has_login"], item["auth_method"]), (False, ""))

    def test_quota_comes_from_the_cache_and_marks_data_kept_after_a_failure(self) -> None:
        cache = UsageCache(path=self.env.cache_path)
        now = 1_000_000.0
        ok = AccountQuota("ok", {"gw": Bucket(90, "2026-11-20T00:00:00Z")})
        cache.record(A, ok, now)
        cache.record(B, ok, now - 100)
        cache.record(B, AccountQuota("timeout"), now)
        cache.save()
        with mock.patch("agylib.cli_core.time.time", return_value=now + 5):
            listed = self.accounts()
        fresh, stale = listed[0]["quota"], listed[1]["quota"]
        assert isinstance(fresh, dict) and isinstance(stale, dict)
        self.assertEqual(fresh["state"], "ok")
        self.assertEqual(fresh["buckets"], {"gw": {"pct": 90, "reset": "2026-11-20T00:00:00Z"}})
        self.assertEqual((stale["state"], stale["failure"]), ("ok", "timeout"))
        self.assertEqual(stale["stale_for"], 105.0)

    def test_the_raw_text_of_a_failed_probe_stays_out_of_the_app_data(self) -> None:
        cache = UsageCache(path=self.env.cache_path)
        cache.record(A, AccountQuota("error", message="rpc error: code = Unavailable"), 1.0)
        cache.save()
        quota = self.accounts()[0]["quota"]
        assert isinstance(quota, dict)
        self.assertEqual(quota["state"], "error")
        self.assertNotIn("message", quota)

    def test_a_refused_location_is_told_apart_from_other_refusals(self) -> None:
        cache = UsageCache(path=self.env.cache_path)
        cache.record(A, AccountQuota("unsupported_region"), 1.0)
        cache.record(B, AccountQuota("ineligible"), 1.0)
        cache.save()
        listed = self.accounts()
        region, other = listed[0]["quota"], listed[1]["quota"]
        assert isinstance(region, dict) and isinstance(other, dict)
        self.assertEqual((region["state"], other["state"]), ("unsupported_region", "ineligible"))

    def test_each_account_lists_the_models_from_its_own_last_good_answer(self) -> None:
        cache = UsageCache(path=self.env.cache_path)
        flash = {"gemini": ("Gemini 3.8 Flash",)}
        newer = {"gemini": ("Gemini 4 Neon", "Gemini 3.8 Flash"), "claude": ("Claude Opus 5.5",)}
        cache.record(A, AccountQuota("ok", members=flash), 1.0)
        cache.record(B, AccountQuota("ok", members=newer), 1.0)
        cache.record(C, AccountQuota("ok", members=newer), 1.0)
        # A failed probe says nothing about what the account may use.
        cache.record(C, AccountQuota("timeout"), 2.0)
        cache.save()
        self.assertEqual(
            [self.quota_of(item).get("models") for item in self.accounts()],
            [
                {"gemini": ["Gemini 3.8 Flash"]},
                {"gemini": ["Gemini 4 Neon", "Gemini 3.8 Flash"], "claude": ["Claude Opus 5.5"]},
                {"gemini": ["Gemini 4 Neon", "Gemini 3.8 Flash"], "claude": ["Claude Opus 5.5"]},
            ],
        )

    def test_an_answer_that_names_no_models_adds_no_model_list(self) -> None:
        cache = UsageCache(path=self.env.cache_path)
        cache.record(A, AccountQuota("ok", {"gw": Bucket(90, "t")}), 1.0)
        cache.record(B, AccountQuota("unsupported_region"), 1.0)
        cache.save()
        for item in self.accounts()[:2]:
            self.assertNotIn("models", self.quota_of(item))
        self.assertNotIn("groups", self.result("accounts"))

    def test_no_slot_login_is_reported_as_none(self) -> None:
        self.keychain.delete("gemini", "antigravity")
        self.assertIsNone(self.result("accounts")["slot_email"])


class EditCommandTest(CoreCommandTest):
    def test_rotation_toggles_membership(self) -> None:
        self.assertEqual(self.result("rotation", B, "off"), {"ok": True})
        self.assertEqual(self.env.manual_only_file.read_text().split(), [B])
        self.assertEqual(self.result("rotation", B, "on"), {"ok": True})
        self.assertEqual(self.env.manual_only_file.read_text().split(), [])

    def test_rotation_of_an_unknown_account_is_an_error(self) -> None:
        code, out, _ = self.run_command("rotation", "nobody@x.com", "off")
        self.assertEqual(code, 1)
        self.assertIn("不在账号列表", str(self.lines(out)[0]["error"]))

    def test_remove_forgets_the_account_and_its_stored_login(self) -> None:
        self.result("remove", B)
        self.assertEqual(load_accounts(self.env.accounts_file), [A, C])
        self.assertIsNone(self.env.store.backup_raw(B))
        self.assertEqual(self.env.store.current_email(), A)

    def test_a_failed_removal_says_what_to_do_and_journals_the_cause(self) -> None:
        refusal = AccountError("没能清除登录信息，请确认钥匙串已解锁后再试", "keychain said no")
        with mock.patch.object(self.env.store, "delete_backup", side_effect=refusal):
            code, out, _ = self.run_command("remove", B)
        self.assertEqual((code, self.lines(out)), (1, [{"error": str(refusal)}]))
        self.assertIn("keychain said no", self.env.journal_file.read_text(encoding="utf-8"))


class SetupCommandTest(CoreCommandTest):
    def test_health_reports_missing_pieces(self) -> None:
        payload = self.result("health")
        self.assertTrue(payload["agy_installed"])
        self.assertIsNotNone(payload["hook_problem"])
        self.assertFalse(payload["recovered_login"])

    def test_installing_the_hook_clears_the_problem(self) -> None:
        self.env.hook_bin.write_text("#!/bin/sh\n")
        self.env.hook_bin.chmod(0o755)
        self.assertEqual(self.result("install-hook"), {"changed": True})
        self.assertEqual(self.result("install-hook"), {"changed": False})
        self.assertIsNone(self.result("health")["hook_problem"])
        self.assertIn(hooks.HOOK_NAME, self.env.hooks_file.read_text())

    def test_a_settings_file_that_cannot_be_edited_is_explained_in_plain_words(self) -> None:
        self.env.hooks_file.write_text("{not json", encoding="utf-8")
        code, out, _ = self.run_command("install-hook")
        (reply,) = self.lines(out)
        self.assertEqual(code, 1)
        self.assertNotIn(str(self.env.hooks_file), str(reply["error"]))
        self.assertIn(str(self.env.hooks_file), self.env.journal_file.read_text(encoding="utf-8"))

    def test_health_restores_a_login_lost_to_a_dead_sign_in_attempt(self) -> None:
        self.env.owner_file.write_text(B)
        self.keychain.delete("gemini", "antigravity")
        self.assertTrue(self.result("health")["recovered_login"])
        self.assertEqual(self.env.store.current_email(), B)

    def test_models_are_listed_by_id_and_name(self) -> None:
        with mock.patch.object(models, "list_models", return_value=[Model("m-1", "Model One")]):
            self.assertEqual(
                self.result("models"), {"models": [{"id": "m-1", "name": "Model One"}]}
            )


class RefreshCommandTest(CoreCommandTest):
    def test_reports_progress_for_each_stale_account_then_done(self) -> None:
        with mock.patch.object(refresh, "query_usage", return_value=GOOD):
            code, out, _ = self.run_command("refresh", "--force")
        self.assertEqual(code, 0)
        events = self.lines(out)
        self.assertEqual([e["event"] for e in events], ["progress"] * 3 + ["done"])
        self.assertEqual([e["email"] for e in events[:3]], ACCOUNTS)
        self.assertEqual(events[0]["total"], 3)
        self.assertEqual(UsageCache.load(self.env.cache_path).get(B) is not None, True)

    def test_a_session_waiting_for_the_slot_makes_it_step_aside(self) -> None:
        def yielding(abort: AbortCheck | None = None) -> UsageResult:
            return UsageResult(-1, "", "", "yielded")

        with mock.patch.object(refresh, "query_usage", side_effect=yielding):
            code, out, _ = self.run_command("refresh", "--force")
        self.assertEqual((code, self.lines(out)[-1]), (0, {"event": "yielded"}))
        self.assertEqual(self.env.store.current_email(), A)


class AddAccountCommandTest(CoreCommandTest):
    def setUp(self) -> None:
        super().setUp()
        for patch in (
            mock.patch("agylib.probe.QUOTA_GEMINI_DIR", self.tmp / "gemini"),
            mock.patch("agylib.probe.REAL_GEMINI_DIR", self.tmp / "real-gemini"),
            mock.patch("agylib.probe.PROBE_BIN_DIR", self.tmp / "bin"),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        read_end, write_end = os.pipe()
        self.addCleanup(os.close, read_end)
        self.addCleanup(os.close, write_end)
        self.stdin_fd = read_end

    def add(self, step: dict[str, object]) -> tuple[int, list[dict[str, object]]]:
        plan = write_plan(self.tmp, [step])
        with mock.patch.dict(os.environ, {"FAKE_AGY_PLAN": str(plan)}):
            code, out, _ = self.run_command("add-account", stdin_fd=self.stdin_fd)
        return code, self.lines(out)

    def test_a_new_account_is_reported_and_listed(self) -> None:
        code, events = self.add({"login_email": "new@x.com", "login_auto_after": 0.2})
        self.assertEqual(code, 0)
        self.assertEqual(
            events[-1],
            {"event": "added", "email": "new@x.com", "is_new": True, "auth_method": "consumer"},
        )
        self.assertEqual(events[0]["event"], "url")
        self.assertEqual(load_accounts(self.env.accounts_file), [*ACCOUNTS, "new@x.com"])

    def test_a_failed_attempt_reports_why(self) -> None:
        code, events = self.add({"adopt_email": B})
        self.assertEqual(code, 1)
        self.assertEqual(events[-1]["event"], "error")
        self.assertIn("打断", str(events[-1]["message"]))
        self.assertIn("打断", self.env.journal_file.read_text(encoding="utf-8"))

    def test_closing_the_app_side_cancels(self) -> None:
        read_end, write_end = os.pipe()
        os.close(write_end)
        self.addCleanup(os.close, read_end)
        plan = write_plan(self.tmp, [{"login_email": "new@x.com", "login_code": "X"}])
        with mock.patch.dict(os.environ, {"FAKE_AGY_PLAN": str(plan)}):
            code, out, _ = self.run_command("add-account", stdin_fd=read_end)
        self.assertEqual((code, self.lines(out)[-1]), (130, {"event": "cancelled"}))


class LaunchCommandTest(CoreCommandTest):
    def setUp(self) -> None:
        super().setUp()
        self.addCleanup(os.chdir, Path.cwd())
        self.workdir = self.tmp / "project"
        self.workdir.mkdir()
        self.status_file = self.tmp / "status" / "s1.json"

    def run_launch(
        self, *extra: str, account: str = B, steps: list[dict[str, object]] | None = None
    ) -> tuple[int, str, str]:
        plan = write_plan(self.tmp, steps or [{"exit_after": 0.2}])
        argv = ["launch", "--account", account, "--status-file", str(self.status_file), *extra]
        with mock.patch.dict(os.environ, {"FAKE_AGY_PLAN": str(plan)}):
            return self.run_command(*argv)

    def launch(
        self, *extra: str, account: str = B, steps: list[dict[str, object]] | None = None
    ) -> int:
        return self.run_launch(*extra, account=account, steps=steps)[0]

    def record(self) -> list[dict[str, object]]:
        path = self.tmp / "record.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()]

    def status(self) -> dict[str, object]:
        status: dict[str, object] = json.loads(self.status_file.read_text())
        return status

    def test_a_pinned_session_runs_in_the_folder_on_that_account_and_model(self) -> None:
        code = self.launch("--cwd", str(self.workdir), "--model", "gemini-3.8-flash-high")
        self.assertEqual(code, 0)
        (launch,) = self.record()
        self.assertEqual(launch["slot"], B)
        self.assertEqual(Path(str(launch["cwd"])).resolve(), self.workdir.resolve())
        argv = launch["argv"]
        assert isinstance(argv, list)
        self.assertEqual(argv[:2], ["--model", "gemini-3.8-flash-high"])
        self.assertEqual(self.status()["mode"], "pinned")
        self.assertEqual(self.status()["account"], B)
        self.assertEqual(self.env.store.current_email(), A)

    def test_an_automatic_session_starts_on_a_pool_account(self) -> None:
        self.env.manual_only_file.write_text(f"{A}\n")
        code = self.launch("--cwd", str(self.workdir), account="auto")
        self.assertEqual(code, 0)
        self.assertEqual(self.record()[0]["slot"], B)
        self.assertEqual(self.status()["mode"], "auto")

    def test_resuming_reopens_the_conversation(self) -> None:
        self.launch("--cwd", str(self.workdir), "--resume", "conv-123")
        argv = self.record()[0]["argv"]
        assert isinstance(argv, list)
        self.assertIn("--conversation=conv-123", argv)

    def test_an_unknown_account_never_starts_agy(self) -> None:
        code, out, err = self.run_launch("--cwd", str(self.workdir), account="nobody@x.com")
        self.assertEqual(code, 2)
        self.assertEqual(self.status()["state"], "failed")
        self.assertIn("不在账号列表", str(self.status()["message"]))
        self.assertFalse((self.tmp / "record.jsonl").exists())
        # The terminal stays empty: the banner above it carries the explanation.
        self.assertEqual((out, err), ("", ""))

    def test_a_pinned_session_that_runs_dry_notifies_in_the_apps_name(self) -> None:
        steps: list[dict[str, object]] = [{"events": [quota_event()], "exit_after": 0.8}]
        with (
            # The supervisor's real timings (a 2 s credential grace) outlast this short fake agy.
            mock.patch.object(cli_core, "Supervisor", partial(Supervisor, settings=TEST_SETTINGS)),
            mock.patch.object(cli_core, "desktop_notification") as notify,
        ):
            code, _, err = self.run_launch("--cwd", str(self.workdir), steps=steps)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.status()["state"], "exhausted")
        notify.assert_called_once()
        self.assertEqual(notify.call_args.kwargs["title"], "Agy 管家")

    def test_a_missing_folder_never_starts_agy(self) -> None:
        code = self.launch("--cwd", str(self.tmp / "gone"))
        self.assertEqual(code, 2)
        self.assertIn("工作目录", str(self.status()["message"]))
        self.assertFalse((self.tmp / "record.jsonl").exists())

    def test_old_launch_logs_are_cleaned_up(self) -> None:
        self.env.launch_log_dir.mkdir()
        old, new = self.env.launch_log_dir / "old.log", self.env.launch_log_dir / "new.log"
        old.write_text("x")
        new.write_text("x")
        os.utime(old, (1, 1))
        self.launch("--cwd", str(self.workdir))
        self.assertEqual((old.exists(), new.exists()), (False, True))


if __name__ == "__main__":
    unittest.main()
