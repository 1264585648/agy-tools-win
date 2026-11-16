"""Rendering must stay byte-identical to the original agyq.

The golden files were captured by running the original `agyq` (git 57f16e8) against
tests/fixtures with its collaborators stubbed; reset strings are plain text so no
wall-clock value leaks into the output.
"""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from datetime import datetime
from unittest import mock

from agylib import render
from agylib.quota import AccountQuota
from tests.support import FIXTURES

GOLDEN = FIXTURES.parent / "golden"
CURRENT = "b@x.com"
CACHE_AGE_SECONDS = 125


def _capture(func: object, *args: object, **kwargs: object) -> bytes:
    assert callable(func)
    buffer = io.StringIO(newline="")
    with contextlib.redirect_stdout(buffer):
        func(*args, **kwargs)
    return buffer.getvalue().encode("utf-8")


def _matrix_data() -> dict[str, AccountQuota]:
    raw = json.loads((FIXTURES / "matrix_cache.json").read_text(encoding="utf-8"))
    parsed = {email: AccountQuota.from_json(entry) for email, entry in raw["data"].items()}
    return {email: quota for email, quota in parsed.items() if quota is not None}


class GoldenTest(unittest.TestCase):
    def test_matrix_matches_original(self) -> None:
        data = _matrix_data()
        self.assertEqual(len(data), 8)
        for is_tty, name in ((True, "matrix_color.bin"), (False, "matrix_plain.bin")):
            actual = _capture(
                render.render_matrix_view, data, CURRENT, is_tty, cache_age_sec=CACHE_AGE_SECONDS
            )
            self.assertEqual(actual, (GOLDEN / name).read_bytes(), name)

    def test_single_view_matches_original(self) -> None:
        text = (FIXTURES / "usage.txt").read_text(encoding="utf-8")
        for is_tty, name in ((True, "single_color.bin"), (False, "single_plain.bin")):
            actual = _capture(render.render_single_view, text, is_tty, CURRENT)
            self.assertEqual(actual, (GOLDEN / name).read_bytes(), name)

    def test_single_view_without_rows_echoes_the_text(self) -> None:
        self.assertEqual(_capture(render.render_single_view, "boom", False, ""), b"boom\r\n")


class FormatResetTimeTest(unittest.TestCase):
    NOW = datetime.fromisoformat("2026-11-16T12:00:00+08:00")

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
