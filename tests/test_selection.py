from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agylib import selection
from agylib.accounts import AccountStore
from agylib.quota import AccountQuota, Bucket, Status
from agylib.selection import Choice, Family, family_of, pick_account, rank, score
from agylib.usage_cache import UsageCache, advance
from tests.support import FakeKeychain

UNUSABLE: tuple[Status, ...] = (
    "error",
    "no_keychain",
    "ineligible",
    "unsupported_region",
    "parse_err",
    "auth_failed",
    "timeout",
)


def ok(gw: int = 100, g5: int = 100, cw: int = 100, c5: int = 100) -> AccountQuota:
    buckets = {"gw": Bucket(gw), "g5": Bucket(g5), "cw": Bucket(cw), "c5": Bucket(c5)}
    return AccountQuota("ok", buckets)


class FamilyTest(unittest.TestCase):
    def test_models(self) -> None:
        self.assertEqual(family_of("gemini-3.8-flash-high"), "gemini")
        self.assertEqual(family_of("Gemini-Pro"), "gemini")
        self.assertEqual(family_of("claude-sonnet-4"), "claude")
        self.assertEqual(family_of("gpt-oss-120b"), "claude")
        self.assertIsNone(family_of("mystery"))
        self.assertIsNone(family_of(""))


class ScoreTest(unittest.TestCase):
    def test_uses_the_tightest_bucket_of_the_family(self) -> None:
        quota = ok(gw=80, g5=35, cw=10, c5=90)
        self.assertEqual(score(quota, "gemini"), 35)
        self.assertEqual(score(quota, "claude"), 10)
        self.assertEqual(score(quota, None), 10)

    def test_unusable_accounts_score_minus_one(self) -> None:
        for status in UNUSABLE:
            self.assertEqual(score(AccountQuota(status), "gemini"), -1, status)

    def test_a_status_other_than_ok_never_counts_whatever_buckets_it_carries(self) -> None:
        # The cache file is external input: nothing stops an entry from pairing a
        # failed status with leftover healthy buckets.
        for status in UNUSABLE:
            self.assertEqual(score(AccountQuota(status, ok().buckets), "gemini"), -1, status)

    def test_an_unknown_bucket_of_the_family_disqualifies(self) -> None:
        partial = AccountQuota(
            "ok", {"gw": Bucket(90), "g5": Bucket(-1), "cw": Bucket(90), "c5": Bucket(90)}
        )
        self.assertEqual(score(partial, "gemini"), -1)
        self.assertEqual(score(partial, "claude"), 90)
        missing = AccountQuota("ok", {"gw": Bucket(90)})
        self.assertEqual(score(missing, "gemini"), -1)


class RankTest(unittest.TestCase):
    def test_best_cached_first_current_excluded_ties_keep_file_order(self) -> None:
        cached = {
            "a": ok(gw=10),
            "b": ok(gw=90),
            "c": ok(gw=50),
            "d": ok(gw=50),
            "e": AccountQuota("error"),
        }
        order = rank(["a", "b", "c", "d", "e", "f"], "b", cached, "gemini")
        self.assertEqual(order, ["c", "d", "a", "e", "f"])

    def test_family_decides_the_order(self) -> None:
        cached = {"a": ok(gw=10, cw=90), "b": ok(gw=90, cw=10)}
        self.assertEqual(rank(["a", "b"], "x", cached, "gemini"), ["b", "a"])
        self.assertEqual(rank(["a", "b"], "x", cached, "claude"), ["a", "b"])


class PickTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = AccountStore(FakeKeychain(), Path(self._tmp.name) / "slot.lock")
        self.probed: list[str] = []

    def _pick(
        self,
        live: dict[str, AccountQuota],
        cached: dict[str, AccountQuota] | UsageCache,
        family: Family | None = "gemini",
    ) -> Choice | None:
        def probe(_store: AccountStore, token: str | None) -> AccountQuota:
            assert token is not None
            self.probed.append(token)
            return live[token]

        known = (
            cached
            if isinstance(cached, UsageCache)
            else UsageCache({email: advance(None, quota, 0.0) for email, quota in cached.items()})
        )
        # The fake backup token is just the account name.
        with (
            mock.patch.object(selection, "probe_token", side_effect=probe),
            mock.patch.object(UsageCache, "load", return_value=known),
            mock.patch.object(AccountStore, "backup_raw", side_effect=lambda email: email),
        ):
            return pick_account(self.store, [*live, "cur"], "cur", family)

    def test_stops_at_the_first_good_account_in_cache_order(self) -> None:
        live = {"a": ok(gw=90), "b": ok(gw=90), "c": ok(gw=90)}
        cached = {"a": ok(gw=10), "b": ok(gw=80), "c": ok(gw=99)}
        self.assertEqual(self._pick(live, cached), Choice("c", 90))
        self.assertEqual(self.probed, ["c"])

    def test_stale_cache_is_corrected_by_the_live_probe(self) -> None:
        live = {"a": ok(gw=0), "b": ok(gw=70)}
        cached = {"a": ok(gw=100), "b": ok(gw=50)}
        self.assertEqual(self._pick(live, cached), Choice("b", 70))
        self.assertEqual(self.probed, ["a", "b"])

    def test_a_failed_probe_does_not_hide_what_was_known_before(self) -> None:
        # a's latest probe failed but it was nearly full before, so it is still tried first.
        known = UsageCache(
            {
                "a": advance(advance(None, ok(gw=95), 1.0), AccountQuota("timeout"), 2.0),
                "b": advance(None, ok(gw=60), 2.0),
            }
        )
        live = {"a": ok(gw=90), "b": ok(gw=60)}
        self.assertEqual(self._pick(live, known), Choice("a", 90))
        self.assertEqual(self.probed, ["a"])

    def test_falls_back_to_the_best_account_with_any_quota(self) -> None:
        live = {"a": ok(gw=5), "b": ok(gw=15), "c": ok(gw=0), "d": AccountQuota("error")}
        self.assertEqual(self._pick(live, {}), Choice("b", 15))
        self.assertEqual(sorted(self.probed), ["a", "b", "c", "d"])

    def test_nothing_usable(self) -> None:
        live = {"a": ok(gw=0), "b": AccountQuota("ineligible")}
        self.assertIsNone(self._pick(live, {}))

    def test_family_is_respected(self) -> None:
        live = {"a": ok(gw=0, cw=90)}
        self.assertIsNone(self._pick(live, {}, "gemini"))
        self.assertEqual(self._pick(live, {}, "claude"), Choice("a", 90))


if __name__ == "__main__":
    unittest.main()
