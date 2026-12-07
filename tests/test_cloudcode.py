"""Quota read straight from Cloud Code: interpretation, fallback, and refreshes without agy."""

from __future__ import annotations

import json
import unittest
from collections.abc import Mapping
from unittest import mock

from agylib import refresh
from agylib.accounts import BACKUP_SERVICE, SLOT_ACCOUNT, SLOT_SERVICE, AccountStore
from agylib.catalog import ModelCatalog
from agylib.cloud_relay import CloudMeta
from agylib.cloudcode import DirectAnswer, DirectQuotaSource, fetch_account, usage_report
from agylib.google_api import GoogleNetworkError, HttpReply, Transport
from agylib.osapi.credstore import MemoryKeychain
from agylib.quota import AccountQuota
from agylib.usage_cache import UsageCache
from tests.helpers import make_login, temp_dir

NOW = 1_800_000_000.0

SUMMARY = {
    "groups": [
        {
            "displayName": "Gemini Models",
            "description": "Models within this group: Gemini 4 Neon, Gemini 3.8 Flash",
            "buckets": [
                {
                    "window": "weekly",
                    "remainingFraction": 0.73,
                    "resetTime": "2026-12-03T07:02:06Z",
                },
                {"window": "5h", "resetTime": "2026-11-26T12:02:06Z"},  # zero is left out
            ],
        },
        {
            "displayName": "Claude and GPT models",
            "description": "Models within this group: Claude Opus 5.5",
            "buckets": [
                {"window": "weekly", "remainingFraction": 1},
                {"window": "5h", "remainingFraction": 1},
            ],
        },
    ]
}
MODELS = {
    "defaultAgentModelId": "neon",
    "models": {"neon": {"displayName": "Gemini 4 Neon", "tagTitle": "New"}},
    "agentModelSorts": [{"groups": [{"modelIds": ["neon"]}]}],
}
ASSIST = {"cloudaicompanionProject": "p1", "paidTier": {"id": "g1-pro-tier", "name": "Pro"}}


class FakeTransport(Transport):
    """Answers by URL suffix; an Exception value is raised instead."""

    def __init__(self, replies: Mapping[str, object]) -> None:
        self.replies = dict(replies)
        self.calls: list[str] = []

    def post(self, url: str, body: bytes, headers: dict[str, str]) -> HttpReply:
        self.calls.append(url)
        for suffix, reply in self.replies.items():
            if url.endswith(suffix):
                if isinstance(reply, Exception):
                    raise reply
                if isinstance(reply, HttpReply):
                    return reply
                return HttpReply(200, json.dumps(reply).encode())
        return HttpReply(404, b"")


def healthy(**overrides: object) -> FakeTransport:
    replies: dict[str, object] = {
        "/token": {"access_token": "ya29.x", "expires_in": 3599},
        ":loadCodeAssist": ASSIST,
        ":fetchUserInfo": {"regionCode": "US"},
        ":retrieveUserQuotaSummary": SUMMARY,
        ":fetchAvailableModels": MODELS,
    }
    replies.update(overrides)
    return FakeTransport(replies)


class ReportTest(unittest.TestCase):
    def test_summary_reads_like_agys_usage_with_missing_fraction_as_empty(self) -> None:
        report = json.loads(usage_report(SUMMARY))
        buckets = report["command"]["data"]["groups"][0]["buckets"]
        self.assertEqual(buckets[0]["remaining_fraction"], 0.73)
        self.assertEqual(buckets[1]["remaining_fraction"], 0.0)


class FetchAccountTest(unittest.TestCase):
    def test_healthy_account_gives_quota_tier_region_and_models(self) -> None:
        answer = fetch_account(healthy(), make_login("a@x.com"))
        assert answer is not None
        quota = answer.quota
        self.assertEqual(
            (quota.status, quota.tier_id, quota.region_code), ("ok", "g1-pro-tier", "US")
        )
        self.assertEqual(quota.buckets["gw"].pct, 73)
        self.assertEqual(quota.buckets["g5"].pct, 0)
        self.assertEqual(quota.buckets["cw"].pct, 100)
        self.assertIn("Gemini 4 Neon", quota.members["gemini"])
        self.assertEqual(answer.meta.agent_models, (("neon", "Gemini 4 Neon"),))
        self.assertEqual(answer.meta.default_model, "neon")

    def test_revoked_login_is_auth_failed(self) -> None:
        transport = healthy(**{"/token": HttpReply(400, b'{"error": "invalid_grant"}')})
        answer = fetch_account(transport, make_login("a@x.com"))
        assert answer is not None
        self.assertEqual(answer.quota.status, "auth_failed")

    def test_a_rejected_client_is_not_blamed_on_the_account(self) -> None:
        transport = healthy(**{"/token": HttpReply(401, b'{"error": "invalid_client"}')})
        self.assertIsNone(fetch_account(transport, make_login("a@x.com")))

    def test_location_refusal_is_unsupported_region(self) -> None:
        refusal = HttpReply(403, b'{"error": {"message": "not available in your location"}}')
        answer = fetch_account(healthy(**{":loadCodeAssist": refusal}), make_login("a@x.com"))
        assert answer is not None
        self.assertEqual(answer.quota.status, "unsupported_region")

    def test_account_without_a_tier_is_ineligible(self) -> None:
        assist = {"ineligibleTiers": [{"reasonCode": "INELIGIBLE_ACCOUNT"}]}
        answer = fetch_account(healthy(**{":loadCodeAssist": assist}), make_login("a@x.com"))
        assert answer is not None
        self.assertEqual(answer.quota.status, "ineligible")

    def test_network_down_reports_error_while_unknown_answer_is_left_to_agy(self) -> None:
        down = healthy(**{"/token": GoogleNetworkError("offline")})
        answer = fetch_account(down, make_login("a@x.com"))
        assert answer is not None
        self.assertEqual(answer.quota.status, "error")
        odd = healthy(**{":retrieveUserQuotaSummary": {"groups": []}})
        self.assertIsNone(fetch_account(odd, make_login("a@x.com")))

    def test_next_host_is_tried_when_the_first_is_unavailable(self) -> None:
        transport = healthy()
        transport.replies = {
            "daily-cloudcode-pa.googleapis.com/v1internal:loadCodeAssist": HttpReply(503, b""),
            **transport.replies,
        }
        answer = fetch_account(transport, make_login("a@x.com"))
        assert answer is not None
        self.assertEqual(answer.quota.status, "ok")
        self.assertTrue(
            any("sandbox" in url and "loadCodeAssist" in url for url in transport.calls)
        )


class SourceTest(unittest.TestCase):
    def test_one_failing_account_does_not_sink_the_others(self) -> None:
        def fetch(_transport: Transport, raw: str) -> DirectAnswer | None:
            if "b@x.com" in raw:
                raise RuntimeError("boom")
            return DirectAnswer(AccountQuota("ok"), CloudMeta())

        source = DirectQuotaSource(FakeTransport({}), fetch, workers=2)
        seen: list[str] = []
        answers = source.fetch_many(
            {"a@x.com": make_login("a@x.com"), "b@x.com": make_login("b@x.com")},
            lambda email, _answer: seen.append(email),
        )
        self.assertEqual(set(answers), {"a@x.com"})
        self.assertEqual(sorted(seen), ["a@x.com", "b@x.com"])


class RefreshTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = temp_dir(self)
        keychain = MemoryKeychain(
            {
                (SLOT_SERVICE, SLOT_ACCOUNT): make_login("a@x.com"),
                (BACKUP_SERVICE, "b@x.com"): make_login("b@x.com"),
            }
        )
        self.store = AccountStore(keychain, self.tmp / "slot.lock")
        self.cache_path, self.catalog_path = self.tmp / "quota.json", self.tmp / "models.json"

    def _refresh(self, direct: DirectQuotaSource) -> mock.Mock:
        usage = mock.Mock(side_effect=AssertionError("agy should not have been started"))
        with mock.patch.object(refresh, "query_usage", usage):
            refresh.refresh_stale(
                self.store,
                ["a@x.com", "b@x.com"],
                force=True,
                cache_path=self.cache_path,
                catalog_path=self.catalog_path,
                clock=lambda: NOW,
                direct=direct,
            )
        return usage

    def test_every_account_is_recorded_with_models_and_the_slot_untouched(self) -> None:
        before = self.store.slot_raw()
        self._refresh(DirectQuotaSource(healthy()))
        cache = UsageCache.load(self.cache_path)
        catalog = ModelCatalog.load(self.catalog_path)
        for email in ("a@x.com", "b@x.com"):
            entry = cache.get(email)
            assert entry is not None
            self.assertEqual(entry.latest.quota.status, "ok")
            self.assertEqual(catalog.default_model(email), "neon")
        self.assertEqual(self.store.slot_raw(), before)

    def test_undecided_accounts_fall_back_to_agy(self) -> None:
        odd = DirectQuotaSource(healthy(**{":retrieveUserQuotaSummary": {"groups": []}}))
        with self.assertRaises(AssertionError):
            self._refresh(odd)

    def test_offline_accounts_do_not_spawn_agy_fallback(self) -> None:
        down = DirectQuotaSource(healthy(**{"/token": GoogleNetworkError("offline")}))
        self._refresh(down)
        cache = UsageCache.load(self.cache_path)
        for email in ("a@x.com", "b@x.com"):
            entry = cache.get(email)
            assert entry is not None
            self.assertEqual(entry.latest.quota.status, "error")


if __name__ == "__main__":
    unittest.main()
