"""Rendering is pinned byte for byte by the golden files in tests/golden.

Reset strings in the fixtures are plain text, so no wall-clock value leaks into the output.
After an intended change to the rendering, review the diff of the golden files and regenerate
them with UPDATE_GOLDEN=1.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import unittest
from datetime import datetime
from unittest import mock

from agylib import render
from agylib.quota import AccountQuota, Bucket, Status
from agylib.usage_cache import AccountView
from tests.support import FIXTURES

GOLDEN = FIXTURES.parent / "golden"
CURRENT = "b@x.com"
CACHE_AGE_SECONDS = 125
FROZEN_NOW = datetime.fromisoformat("2026-11-16T12:00:00+08:00")


def _capture(func: object, *args: object, **kwargs: object) -> bytes:
    assert callable(func)
    buffer = io.StringIO(newline="")
    with contextlib.redirect_stdout(buffer):
        func(*args, **kwargs)
    return buffer.getvalue().encode("utf-8")


def _render_matrix(data: dict[str, AccountView], is_tty: bool) -> bytes:
    with mock.patch.object(render, "datetime", wraps=datetime) as fake:
        fake.now.return_value = FROZEN_NOW
        return _capture(
            render.render_matrix_view, data, CURRENT, is_tty, cache_age_sec=CACHE_AGE_SECONDS
        )


def _matrix_data() -> dict[str, AccountView]:
    raw = json.loads((FIXTURES / "matrix_quotas.json").read_text(encoding="utf-8"))
    parsed = {email: AccountQuota.from_json(entry) for email, entry in raw.items()}
    return {email: AccountView(quota) for email, quota in parsed.items() if quota is not None}


def _last_good() -> AccountQuota:
    return AccountQuota(
        "ok",
        {
            "gw": Bucket(5, "2026-11-16T03:00:00Z"),  # already reset at FROZEN_NOW
            "g5": Bucket(63, "2026-11-16T06:59:37Z"),
            "cw": Bucket(100, "2026-11-23T03:07:57Z"),
            "c5": Bucket(8, "2026-11-16T07:00:00Z"),
        },
    )


def _stale_matrix() -> dict[str, AccountView]:
    """Every way a row can show old data or a failure, next to a live row for contrast."""
    last_good = _last_good()
    live = AccountQuota(
        "ok",
        {
            "gw": Bucket(5, "2026-11-16T09:00:00Z"),
            "g5": Bucket(63, "2026-11-16T06:59:37Z"),
            "cw": Bucket(100, "2026-11-23T03:07:57Z"),
            "c5": Bucket(8, "2026-11-16T07:00:00Z"),
        },
    )
    refused = "proxyconnect tcp: dial tcp 127.0.0.1:7890: connect: connection refused"
    return {
        "live@x.com": AccountView(live),
        "slow@x.com": AccountView(
            last_good, stale_for=725.0, failure=AccountQuota("timeout"), failures=1
        ),
        "login@x.com": AccountView(
            last_good, stale_for=7380.0, failure=AccountQuota("auth_failed"), failures=3
        ),
        "first@x.com": AccountView(AccountQuota("auth_failed"), failures=1),
        "again@x.com": AccountView(AccountQuota("auth_failed"), failures=2),
        "late@x.com": AccountView(AccountQuota("timeout"), failures=1),
        "odd@x.com": AccountView(AccountQuota("parse_err"), failures=1),
        "boom@x.com": AccountView(AccountQuota("error", message=refused), failures=1),
    }


class GoldenTest(unittest.TestCase):
    def _assert_golden(self, actual: bytes, name: str) -> None:
        if os.environ.get("UPDATE_GOLDEN"):
            (GOLDEN / name).write_bytes(actual)
        self.assertEqual(actual, (GOLDEN / name).read_bytes(), name)

    def test_matrix_matches_golden(self) -> None:
        data = _matrix_data()
        self.assertEqual(len(data), 8)
        for is_tty, name in ((True, "matrix_color.bin"), (False, "matrix_plain.bin")):
            self._assert_golden(_render_matrix(data, is_tty), name)

    def test_stale_and_failed_rows_match_golden(self) -> None:
        for is_tty, name in ((True, "stale_color.bin"), (False, "stale_plain.bin")):
            self._assert_golden(_render_matrix(_stale_matrix(), is_tty), name)

    def test_single_view_matches_original(self) -> None:
        text = (FIXTURES / "usage.json").read_text(encoding="utf-8")
        for is_tty, name in ((True, "single_color.bin"), (False, "single_plain.bin")):
            actual = _capture(render.render_single_view, text, is_tty, CURRENT)
            self.assertEqual(actual, (GOLDEN / name).read_bytes(), name)

    def test_single_view_without_rows_echoes_the_text(self) -> None:
        self.assertEqual(_capture(render.render_single_view, "boom", False, ""), b"boom\r\n")


class StaleAndFailureTest(unittest.TestCase):
    def setUp(self) -> None:
        self.plain = _render_matrix(_stale_matrix(), False).decode("utf-8").split("\r\n")
        self.color = _render_matrix(_stale_matrix(), True).decode("utf-8").split("\r\n")

    def _row(self, lines: list[str], name: str) -> str:
        (row,) = [line for line in lines if line.startswith("│") and f" {name} " in line]
        return row

    def test_every_row_has_the_width_of_the_border(self) -> None:
        table = [line for line in self.plain if line.startswith(("┌", "│", "├", "└"))]
        self.assertEqual(len(table), 12)
        self.assertEqual({render.display_width(line) for line in table}, {76})

    def test_old_data_is_dimmed_not_colour_coded(self) -> None:
        row = self._row(self.color, "slow")
        self.assertIn("\033[2m", row)
        for colour in ("\033[32m", "\033[33m", "\033[1;31m"):
            self.assertNotIn(colour, row)
        # The live row keeps its colours.
        self.assertIn("\033[1;31m", self._row(self.color, "live"))

    def test_a_bucket_that_has_reset_since_is_not_shown_as_nearly_empty(self) -> None:
        row = self._row(self.plain, "slow")
        self.assertIn("已重置", row)
        self.assertNotIn("5%", row)
        self.assertIn(" 63%", row)

    def test_only_live_data_raises_warnings(self) -> None:
        warnings = [line for line in self.plain if line.startswith("⚠️")]
        self.assertEqual(
            [line.split(" 的 ")[0] for line in warnings], ["⚠️  live@x.com", "⚠️  live@x.com"]
        )

    def test_notes_say_why_data_is_old_and_how_old(self) -> None:
        notes = [line for line in self.plain if line.startswith("ℹ️")]
        cause = "…tcp: dial tcp 127.0.0.1:7890: connect: connection refused"
        self.assertEqual(
            notes,
            [
                "ℹ️  slow@x.com: 最新一次查询失败（查询超时），显示的是12分钟前的数据。",
                "ℹ️  login@x.com: 最新一次查询失败（刷新反复失败，请检查网络或重新登录），"
                "显示的是2小时3分前的数据。",
                f"ℹ️  boom@x.com: 查询出错：{cause}",
            ],
        )

    def test_old_data_asks_for_a_login_check_only_once_the_failure_repeats(self) -> None:
        for failures, reason in ((1, "登录刷新失败"), (2, "刷新反复失败，请检查网络或重新登录")):
            view = AccountView(
                _last_good(), stale_for=60.0, failure=AccountQuota("auth_failed"), failures=failures
            )
            lines = _render_matrix({"x@x.com": view}, False).decode("utf-8").split("\r\n")
            notes = [line for line in lines if line.startswith("ℹ️")]
            self.assertEqual(
                notes, [f"ℹ️  x@x.com: 最新一次查询失败（{reason}），显示的是1分钟前的数据。"]
            )

    def test_repeated_failures_other_than_the_login_keep_their_own_wording(self) -> None:
        cases: tuple[tuple[Status, str, str], ...] = (
            ("timeout", "查询超时", "查询超时，稍后自动重试"),
            ("parse_err", "结果无法解析", "无法解析查询结果，稍后自动重试"),
            ("error", "查询出错", "查询失败，稍后自动重试"),
        )
        for status, reason, message in cases:
            with self.subTest(status=status):
                old = AccountView(
                    _last_good(), stale_for=60.0, failure=AccountQuota(status), failures=5
                )
                note = f"ℹ️  x@x.com: 最新一次查询失败（{reason}），显示的是1分钟前的数据。"
                self.assertIn(note, _render_matrix({"x@x.com": old}, False).decode().split("\r\n"))
                bare = AccountView(AccountQuota(status), failures=5)
                self.assertIn(f"[ {message} ]", _render_matrix({"y@x.com": bare}, False).decode())

    def test_failure_messages_name_the_problem_and_the_next_step(self) -> None:
        self.assertIn("[ 登录刷新失败，稍后自动重试 ]", self._row(self.plain, "first"))
        self.assertIn("[ 刷新反复失败，请检查网络或重新登录 ]", self._row(self.plain, "again"))
        self.assertIn("[ 查询超时，稍后自动重试 ]", self._row(self.plain, "late"))
        self.assertIn("[ 无法解析查询结果，稍后自动重试 ]", self._row(self.plain, "odd"))
        self.assertIn("[ 查询失败，稍后自动重试 ]", self._row(self.plain, "boom"))


class TailTest(unittest.TestCase):
    def test_short_text_is_kept_whole(self) -> None:
        self.assertEqual(render._tail("short", 60), "short")
        self.assertEqual(render._tail("a" * 60, 60), "a" * 60)

    def test_long_text_keeps_its_end_from_a_word_boundary(self) -> None:
        self.assertEqual(render._tail("alpha beta gamma delta", 14), "…gamma delta")
        self.assertEqual(render._tail("aaa bbb", 4), "…bbb")
        self.assertEqual(render._tail("aaa bbb", 5), "…bbb")

    def test_text_without_spaces_is_cut_by_columns(self) -> None:
        # Wide characters take two columns each.
        tail = render._tail("写入钥匙串失败详细原因在这里", 11)
        self.assertEqual(tail, "…原因在这里")
        self.assertLessEqual(render.display_width(tail), 11)


class FormatAgeTest(unittest.TestCase):
    def test_units(self) -> None:
        cases = {
            0: "刚刚",
            59: "刚刚",
            60: "1分钟前",
            725: "12分钟前",
            3599: "59分钟前",
            3600: "1小时0分前",
            7380: "2小时3分前",
            86399: "23小时59分前",
            86400: "1天0时前",
            200_000: "2天7时前",
        }
        for seconds, expected in cases.items():
            self.assertEqual(render.format_age(seconds), expected, seconds)


class FormatResetTimeTest(unittest.TestCase):
    NOW = FROZEN_NOW

    def _format(self, text: str, is_tty: bool = False) -> str:
        with mock.patch.object(render, "datetime", wraps=datetime) as fake:
            fake.now.return_value = self.NOW
            return render.format_reset_time(text, is_tty)

    def test_relative_units(self) -> None:
        cases = {
            "2026-11-20T04:00:00Z": "2026-11-20 12:00 (4天0时后)",
            "2026-11-16T06:30:00Z": "2026-11-16 14:30 (2时30分后)",
            "2026-11-16T04:05:00Z": "2026-11-16 12:05 (5分后)",
            "2026-11-16T03:00:00Z": "2026-11-16 11:00 (即将重置)",
        }
        for raw, expected in cases.items():
            self.assertEqual(self._format(raw), expected, raw)

    def test_local_format_is_taken_as_cst(self) -> None:
        self.assertEqual(self._format("2026-11-16 14:30"), "2026-11-16 14:30 (2时30分后)")

    def test_tty_dims_the_relative_part(self) -> None:
        self.assertEqual(
            self._format("2026-11-16T04:05:00Z", is_tty=True),
            "2026-11-16 12:05 \033[2m(5分后)\033[0m",
        )

    def test_unparseable_text_is_returned_stripped(self) -> None:
        self.assertEqual(self._format("  soon "), "soon")
        self.assertEqual(self._format("2026-13-99T00:00:00Z"), "2026-13-99T00:00:00Z")


class BarTest(unittest.TestCase):
    def test_thresholds_and_width(self) -> None:
        self.assertEqual(render.render_bar(100, False), "████ 100%")
        self.assertEqual(render.render_bar(0, False), "░░░░   0%")
        self.assertIn("\033[32m", render.render_bar(51, True))
        self.assertIn("\033[33m", render.render_bar(50, True))
        self.assertIn("\033[33m", render.render_bar(20, True))
        self.assertIn("\033[1;31m", render.render_bar(19, True))

    def test_display_width_counts_wide_characters_and_ignores_ansi(self) -> None:
        self.assertEqual(render.display_width("\033[1m账号\033[0m"), 4)
        self.assertEqual(render.pad_to("账", 4), "账  ")
        self.assertEqual(render.pad_to("ab", 6, "center"), "  ab  ")
        self.assertEqual(render.pad_to("ab", 6, "right"), "    ab")


if __name__ == "__main__":
    unittest.main()
