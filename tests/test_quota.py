from __future__ import annotations

import unittest
from typing import get_args

from agylib import quota
from agylib.quota import AccountQuota, Bucket, Status
from tests.support import FIXTURES

REAL_USAGE = (FIXTURES / "usage_real.txt").read_text(encoding="utf-8")
ALL_STATUSES: tuple[Status, ...] = (
    "ok",
    "no_keychain",
    "ineligible",
    "parse_err",
    "auth_failed",
    "timeout",
    "error",
)


class ParseTest(unittest.TestCase):
    def test_real_capture(self) -> None:
        rows = quota.parse_usage(REAL_USAGE)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0][:3], ("Gemini Models", "Weekly Limit Remaining", "11%"))
        buckets = quota.buckets_from_rows(rows)
        self.assertEqual(
            {key: bucket.pct for key, bucket in buckets.items()},
            {"gw": 11, "g5": 63, "cw": 100, "c5": 100},
        )
        self.assertEqual(buckets["g5"].reset, "2026-11-16T06:59:37Z")

    def test_space_separated_table_is_accepted(self) -> None:
        text = "Gemini Models   Weekly Limit Remaining   40%   2026-11-20T00:00:00Z\n"
        self.assertEqual(len(quota.parse_usage(text)), 1)

    def test_noise_is_ignored(self) -> None:
        self.assertEqual(quota.parse_usage("\nsome banner\nA\tB\tnot-pct\tD\n"), [])

    def test_missing_rows_stay_unknown(self) -> None:
        rows = quota.parse_usage("Gemini Models\tWeekly Limit Remaining\t40%\tt\n")
        buckets = quota.buckets_from_rows(rows)
        self.assertEqual(buckets["gw"], Bucket(40, "t"))
        self.assertEqual(buckets["c5"], Bucket())

    def test_unparseable_percentage_counts_as_zero(self) -> None:
        rows = [("Gemini Models", "Weekly", "x%", "t")]
        self.assertEqual(quota.buckets_from_rows(rows)["gw"].pct, 0)


class QuotaJsonTest(unittest.TestCase):
    def test_round_trip_keeps_the_cache_schema(self) -> None:
        ok = AccountQuota("ok", quota.buckets_from_rows(quota.parse_usage(REAL_USAGE)))
        self.assertEqual(list(ok.to_json()), ["gw", "g5", "cw", "c5", "status"])
        self.assertEqual(AccountQuota.from_json(ok.to_json()), ok)
        failed = AccountQuota("error", message="boom")
        self.assertEqual(failed.to_json(), {"status": "error", "msg": "boom"})
        self.assertEqual(AccountQuota.from_json(failed.to_json()), failed)

    def test_every_status_survives_a_round_trip(self) -> None:
        self.assertEqual(set(ALL_STATUSES), set(get_args(Status)))
        for status in ALL_STATUSES:
            self.assertEqual(
                AccountQuota.from_json(AccountQuota(status).to_json()), AccountQuota(status)
            )

    def test_invalid_entries_are_rejected(self) -> None:
        invalid: tuple[object, ...] = (None, [], {}, {"status": "weird"}, {"status": 3})
        for bad in invalid:
            self.assertIsNone(AccountQuota.from_json(bad), bad)

    def test_only_inconclusive_outcomes_count_as_failures(self) -> None:
        failed = {status for status in ALL_STATUSES if AccountQuota(status).failed}
        self.assertEqual(failed, {"parse_err", "auth_failed", "timeout", "error"})


if __name__ == "__main__":
    unittest.main()
