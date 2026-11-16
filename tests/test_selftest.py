"""agy-auto --selftest bookkeeping: verdicts, sandbox preparation, and the verified marker.

Nothing here starts the real agy; the end-to-end run against it is `agy-auto --selftest`.
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agylib import hooks, selftest
from agylib.events import StopEvent, parse_event
from agylib.selftest import Check, Sandbox
from tests.support import FIXTURES

REAL = parse_event((FIXTURES / "stop_quota_payload.json").read_text(encoding="utf-8").strip())
CONVERSATION = "2bc9bf0f-8f91-4eaa-8e8c-88801bcb8158"


def genuine() -> StopEvent:
    assert REAL is not None
    return REAL


class ScratchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="agy-selftest-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)


class VerifiedMarkerTest(ScratchTest):
    def setUp(self) -> None:
        super().setUp()
        self.agy = self.tmp / "agy"
        self.agy.write_bytes(b"build-1")
        self.marker = self.tmp / "state" / "verified.json"
        patch = mock.patch.multiple(
            "agylib.selftest",
            AGY_BIN=self.agy,
            VERIFIED_FILE=self.marker,
            STATE_DIR=self.marker.parent,
        )
        patch.start()
        self.addCleanup(patch.stop)

    def test_an_agy_that_never_passed_gets_a_hint(self) -> None:
        self.assertIn("--selftest", selftest.unverified_hint() or "")

    def test_a_verified_agy_gets_none(self) -> None:
        selftest._record_verified()
        self.assertIsNone(selftest.unverified_hint())

    def test_a_different_build_is_unverified_again(self) -> None:
        selftest._record_verified()
        self.agy.write_bytes(b"build-22")
        self.assertIsNotNone(selftest.unverified_hint())

    def test_same_size_but_touched_binary_is_unverified_again(self) -> None:
        selftest._record_verified()
        os.utime(self.agy, ns=(1_000_000_000, 2_000_000_000))
        self.assertIsNotNone(selftest.unverified_hint())

    def test_a_damaged_marker_means_unverified(self) -> None:
        self.marker.parent.mkdir()
        for content in ("{not json", "[1]", '{"agy": "nope"}', ""):
            with self.subTest(content=content):
                self.marker.write_text(content, encoding="utf-8")
                self.assertIsNotNone(selftest.unverified_hint())

    def test_a_missing_agy_is_reported_rather_than_crashing(self) -> None:
        self.agy.unlink()
        self.assertIsNotNone(selftest.unverified_hint())


class SandboxTest(ScratchTest):
    def test_trusts_only_its_work_dir_installs_the_hook_and_copies_agy_state(self) -> None:
        real = self.tmp / "real"
        (real / "antigravity-cli" / "cache").mkdir(parents=True)
        (real / "antigravity-cli" / "cache" / "onboarding.json").write_text("{}", encoding="utf-8")
        (real / "antigravity-cli" / "jetski_state.pbtxt").write_text("state", encoding="utf-8")
        with mock.patch("agylib.selftest.REAL_GEMINI_DIR", real):
            sandbox = selftest.prepare_sandbox(self.tmp / "sandbox")
        state = sandbox.gemini_dir / "antigravity-cli"
        settings = json.loads((state / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings, {"trustedWorkspaces": [str(sandbox.work_dir.resolve())]})
        self.assertTrue((state / "cache" / "onboarding.json").is_file())
        self.assertEqual((state / "jetski_state.pbtxt").read_text(encoding="utf-8"), "state")
        self.assertFalse((state / "cache" / "nux_state.json").exists())
        installed = json.loads((sandbox.gemini_dir / "config/hooks.json").read_text("utf-8"))
        self.assertEqual(installed, {hooks.HOOK_NAME: hooks.hook_entry()})
        self.assertNotEqual(sandbox.gemini_dir, real)


class QuotaChecksTest(unittest.TestCase):
    def test_a_genuine_quota_event_passes_every_check(self) -> None:
        checks, conversation = selftest._quota_checks([genuine()])
        self.assertTrue(all(check.ok for check in checks), checks)
        self.assertEqual(conversation, CONVERSATION)

    def test_no_event_at_all_fails_and_has_no_conversation(self) -> None:
        checks, conversation = selftest._quota_checks([])
        self.assertEqual([check.ok for check in checks], [False])
        self.assertEqual(conversation, "")

    def test_each_missing_piece_fails_its_own_check(self) -> None:
        cases = {
            "额度耗尽被识别为 QUOTA": dataclasses.replace(genuine(), error="boom"),
            "事件带会话 ID": dataclasses.replace(genuine(), conversation_id=""),
            "事件带模型名": dataclasses.replace(genuine(), model_name=""),
        }
        for name, event in cases.items():
            with self.subTest(name=name):
                failed = [c.name for c in selftest._quota_checks([event])[0] if not c.ok]
                self.assertIn(name, failed)

    def test_reset_time_is_expected_in_the_error_text(self) -> None:
        event = dataclasses.replace(
            genuine(), error="RESOURCE_EXHAUSTED (code 429): Individual quota reached."
        )
        failed = [c.name for c in selftest._quota_checks([event])[0] if not c.ok]
        self.assertEqual(failed, ["错误文本含恢复时间"])

    def test_resuming_must_stay_in_the_same_conversation(self) -> None:
        mine, other = genuine(), dataclasses.replace(genuine(), conversation_id="other")
        self.assertTrue(selftest._resume_check([mine, mine], CONVERSATION).ok)
        self.assertFalse(selftest._resume_check([], CONVERSATION).ok)
        self.assertFalse(selftest._resume_check([mine, other], CONVERSATION).ok)


class RunTest(ScratchTest):
    def run_selftest(
        self, preconditions: list[Check], evaluated: list[Check]
    ) -> tuple[int, str, mock.MagicMock, mock.MagicMock]:
        def prepare(root: Path) -> Sandbox:
            log = root / "agy.log"
            log.write_text("first\nlast line\n", encoding="utf-8")
            return Sandbox(root / "gemini", root / "work", log)

        out = io.StringIO()
        with (
            mock.patch("agylib.selftest._preconditions", return_value=preconditions),
            mock.patch("agylib.selftest._evaluate", return_value=evaluated) as evaluate,
            mock.patch("agylib.selftest.prepare_sandbox", prepare),
            mock.patch("agylib.selftest._record_verified") as record,
            contextlib.redirect_stdout(out),
        ):
            code = selftest.run()
        return code, out.getvalue(), evaluate, record

    def test_all_checks_passing_records_the_build_as_verified(self) -> None:
        code, out, _, record = self.run_selftest([Check("前置", True)], [Check("事件", True)])
        self.assertEqual(code, 0)
        self.assertIn("通过  事件", out)
        self.assertIn("自检通过", out)
        record.assert_called_once_with()

    def test_a_failed_precondition_stops_before_touching_agy(self) -> None:
        code, out, evaluate, record = self.run_selftest([Check("前置", False, "缺失")], [])
        self.assertEqual(code, 1)
        self.assertIn("失败  前置  [缺失]", out)
        self.assertIn("自检失败", out)
        evaluate.assert_not_called()
        record.assert_not_called()

    def test_a_failed_check_is_reported_with_the_agy_log_tail(self) -> None:
        code, out, _, record = self.run_selftest(
            [Check("前置", True)], [Check("事件", False, "没有收到")]
        )
        self.assertEqual(code, 1)
        self.assertIn("失败  事件  [没有收到]", out)
        self.assertIn("agy 日志末尾", out)
        self.assertIn("last line", out)
        record.assert_not_called()


if __name__ == "__main__":
    unittest.main()
