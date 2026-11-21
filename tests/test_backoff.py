"""retry_delay: how long to wait after consecutive failures."""

from __future__ import annotations

import unittest

from agylib.backoff import MAX_RETRY_AFTER_SECONDS, RETRY_AFTER_SECONDS, retry_delay


class RetryDelayTest(unittest.TestCase):
    def test_the_first_failure_is_retried_soon(self) -> None:
        self.assertEqual(retry_delay(1), RETRY_AFTER_SECONDS)

    def test_each_further_failure_doubles_the_wait_up_to_the_cap(self) -> None:
        waits = [retry_delay(failures) for failures in range(1, 9)]
        self.assertEqual(waits, [60, 120, 240, 480, 960, *[MAX_RETRY_AFTER_SECONDS] * 3])

    def test_an_odd_count_still_gives_a_sane_wait(self) -> None:
        # A hand-edited file must neither retry at once nor build an astronomical number.
        self.assertEqual(retry_delay(0), RETRY_AFTER_SECONDS)
        self.assertEqual(retry_delay(-5), RETRY_AFTER_SECONDS)
        self.assertEqual(retry_delay(10**9), MAX_RETRY_AFTER_SECONDS)


if __name__ == "__main__":
    unittest.main()
