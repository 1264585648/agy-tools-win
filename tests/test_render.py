"""render.format_reset_time: relative countdowns and agy's "nothing to reset" epoch."""

from __future__ import annotations

import unittest
from datetime import UTC, datetime, timedelta

from agylib.render import NO_RESET, format_reset_time


class FormatResetTimeTest(unittest.TestCase):
    def test_epoch_means_no_reset_pending(self) -> None:
        self.assertEqual(format_reset_time("1970-01-01T00:00:00Z", is_tty=False), NO_RESET)

    def test_future_reset_shows_countdown(self) -> None:
        soon = datetime.now(UTC) + timedelta(hours=4, minutes=10)
        text = format_reset_time(soon.strftime("%Y-%m-%dT%H:%M:%SZ"), is_tty=False)
        self.assertIn("4时", text)

    def test_unparseable_text_is_kept(self) -> None:
        self.assertEqual(format_reset_time("soon", is_tty=False), "soon")


if __name__ == "__main__":
    unittest.main()
