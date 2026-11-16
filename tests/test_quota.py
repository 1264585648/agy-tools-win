from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agylib import quota
from agylib.accounts import AccountError, AccountStore
from agylib.quota import AccountQuota, Bucket, UsageResult
from tests.support import FIXTURES, FakeKeychain, make_token

REAL_USAGE = (FIXTURES / "usage_real.txt").read_text(encoding="utf-8")
ACCOUNTS = ["a@x.com", "b@x.com", "c@x.com"]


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

    def test_invalid_entries_are_rejected(self) -> None:
        invalid: tuple[object, ...] = (None, [], {}, {"status": "weird"}, {"status": 3})
        for bad in invalid:
            self.assertIsNone(AccountQuota.from_json(bad), bad)


class ProbeTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.keychain = FakeKeychain()
        self.keychain.seed(ACCOUNTS, live="a@x.com")
        self.store = AccountStore(self.keychain, Path(self._tmp.name) / "slot.lock")

    def _probe(self, result: UsageResult, token: str | None = "tok") -> AccountQuota:
        with (
            mock.patch.object(quota, "query_usage", return_value=result),
            self.store.locked(),
        ):
            return quota.probe_token(self.store, token or None)

    def test_statuses(self) -> None:
        self.assertEqual(self._probe(UsageResult(0, "", ""), token=None).status, "no_keychain")
        self.assertEqual(self._probe(UsageResult(0, REAL_USAGE, "")).status, "ok")
        self.assertEqual(self._probe(UsageResult(0, "no table", "")).status, "parse_err")
        for stderr in ("Account is NOT ELIGIBLE", "Not available in your location"):
            self.assertEqual(self._probe(UsageResult(1, "", stderr)).status, "ineligible")
        timeout = self._probe(UsageResult(-1, "", "Timeout expired"))
        self.assertEqual((timeout.status, timeout.message), ("error", "Timeout expired"))

    def test_slot_write_failure_is_reported_not_raised(self) -> None:
        store = AccountStore(FakeKeychain(corrupt_writes=True), Path(self._tmp.name) / "l2")
        with store.locked():
            self.assertEqual(quota.probe_token(store, "tok").status, "error")


class RefreshAllTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.keychain = FakeKeychain()
        self.keychain.seed(ACCOUNTS, live="a@x.com")
        self.store = AccountStore(self.keychain, Path(self._tmp.name) / "slot.lock")
        self.live_raw = make_token("a@x.com", access="live")
        self.probed: list[tuple[str | None, str | None]] = []

    def _query(self) -> UsageResult:
        self.probed.append((self.store.current_email(), self.store.slot_raw()))
        return UsageResult(0, REAL_USAGE, "")

    def test_probes_each_account_with_its_token_and_restores_the_slot(self) -> None:
        progress: list[tuple[int, int, str]] = []
        with mock.patch.object(quota, "query_usage", side_effect=self._query):
            result = quota.refresh_all(self.store, ACCOUNTS, lambda *a: progress.append(a))
        self.assertEqual(list(result), ACCOUNTS)
        self.assertEqual([email for email, _ in self.probed], ACCOUNTS)
        # The live account is probed with the live token, the others with their backups.
        self.assertEqual(self.probed[0][1], self.live_raw)
        self.assertEqual(self.probed[1][1], make_token("b@x.com", access="backup"))
        self.assertEqual(self.store.slot_raw(), self.live_raw)
        self.assertEqual(progress, [(1, 3, "a@x.com"), (2, 3, "b@x.com"), (3, 3, "c@x.com")])

    def test_slot_is_restored_even_when_probing_blows_up(self) -> None:
        with (
            mock.patch.object(
                quota, "query_usage", side_effect=[UsageResult(0, "", ""), KeyboardInterrupt()]
            ),
            self.assertRaises(KeyboardInterrupt),
        ):
            quota.refresh_all(self.store, ACCOUNTS)
        self.assertEqual(self.store.slot_raw(), self.live_raw)

    def test_account_without_backup_is_flagged_not_probed(self) -> None:
        del self.keychain.items[("gemini-agy-backup", "b@x.com")]
        with mock.patch.object(quota, "query_usage", side_effect=self._query):
            result = quota.refresh_all(self.store, ACCOUNTS)
        self.assertEqual(result["b@x.com"].status, "no_keychain")
        self.assertEqual(len(self.probed), 2)

    def test_signed_out_slot_raises(self) -> None:
        del self.keychain.items[("gemini", "antigravity")]
        with self.assertRaises(AccountError):
            quota.refresh_all(self.store, ACCOUNTS)

    def test_holds_the_slot_lock_while_probing(self) -> None:
        other = AccountStore(self.keychain, Path(self._tmp.name) / "slot.lock")

        def query() -> UsageResult:
            with self.assertRaises(AccountError), other.locked(timeout=0.2):
                self.fail("refresh_all did not hold the lock")
            return UsageResult(0, REAL_USAGE, "")

        with mock.patch.object(quota, "query_usage", side_effect=query):
            quota.refresh_all(self.store, ["a@x.com"])


class CacheTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "sub" / "quota_cache.json"
        self.data = {
            "a@x.com": AccountQuota("ok", quota.buckets_from_rows(quota.parse_usage(REAL_USAGE)))
        }

    def test_round_trip_and_atomic_write(self) -> None:
        quota.save_cache(self.data, 1000.0, self.path)
        self.assertEqual(quota.read_cache(self.path), (1000.0, self.data))
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ["quota_cache.json"])

    def test_ttl(self) -> None:
        quota.save_cache(self.data, 1000.0, self.path)
        fresh = quota.load_fresh_cache(self.path, now=1000.0 + quota.CACHE_TTL_SECONDS - 1)
        self.assertEqual(fresh, (self.data, quota.CACHE_TTL_SECONDS - 1))
        self.assertIsNone(quota.load_fresh_cache(self.path, now=1000.0 + quota.CACHE_TTL_SECONDS))
        # An expired cache is still readable for ranking purposes.
        self.assertIsNotNone(quota.read_cache(self.path))

    def test_unusable_files_are_misses(self) -> None:
        self.assertIsNone(quota.read_cache(self.path))
        self.path.parent.mkdir(parents=True)
        for content in (
            "",
            "{",
            "[]",
            '{"timestamp": "x", "data": {}}',
            '{"timestamp": 1, "data": {"a": {"status": "?"}}}',
        ):
            self.path.write_text(content, encoding="utf-8")
            self.assertIsNone(quota.read_cache(self.path), content)

    def test_original_cache_file_format_is_read(self) -> None:
        original = json.loads((FIXTURES / "matrix_cache.json").read_text(encoding="utf-8"))
        original["timestamp"] = 5.0
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps(original), encoding="utf-8")
        cached = quota.read_cache(self.path)
        assert cached is not None
        self.assertEqual(len(cached[1]), 8)
        self.assertEqual(cached[1]["e@x.com"].message, "boom")


if __name__ == "__main__":
    unittest.main()
