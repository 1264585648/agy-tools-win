"""Quota taken from Antigravity Tools: conversion, freshness, and refreshes that skip agy."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest import mock

from agylib import refresh
from agylib.accounts import BACKUP_SERVICE, SLOT_ACCOUNT, SLOT_SERVICE, AccountStore
from agylib.catalog import Model, ModelCatalog
from agylib.osapi.credstore import MemoryKeychain
from agylib.quota import AccountQuota
from agylib.tools_quota import (
    AUTO_MAX_AGE_SECONDS,
    FORCED_MAX_AGE_SECONDS,
    ToolsQuotaSource,
    quota_from_record,
)
from agylib.usage_cache import UsageCache
from tests.helpers import make_login, temp_dir

NOW = 1_800_000_000.0


def record(email: str, *, age: float = 60, **quota: object) -> dict[str, object]:
    return {
        "email": email,
        "quota": {
            "last_updated": int(NOW - age),
            "is_forbidden": False,
            "raw_tier": "g1-pro-tier",
            "quota_groups": [
                {
                    "display_name": "Gemini Models",
                    "description": "Models within this group: Gemini 4 Neon, Gemini 3.8 Flash",
                    "buckets": [
                        {"window": "weekly", "remaining_fraction": 0.25, "reset_time": ""},
                        {"window": "5h", "remaining_fraction": 1.0, "reset_time": ""},
                    ],
                }
            ],
            **quota,
        },
    }


def write_tools(root: Path, records: list[dict[str, object]]) -> Path:
    (root / "accounts").mkdir(parents=True)
    for number, item in enumerate(records):
        (root / "accounts" / f"{number}.json").write_text(json.dumps(item), encoding="utf-8")
    return root


class ConversionTest(unittest.TestCase):
    def test_reads_like_agys_usage_report(self) -> None:
        found = quota_from_record(record("a@x.com"))
        assert found is not None
        self.assertEqual(found.fetched_at, NOW - 60)
        self.assertEqual(found.quota.status, "ok")
        self.assertEqual(found.quota.tier_id, "g1-pro-tier")
        self.assertIn("Gemini 4 Neon", found.quota.members.get("gemini", ()))
        self.assertTrue(found.quota.buckets)

    def test_keeps_what_only_agy_knows_from_the_last_probe(self) -> None:
        previous = AccountQuota("ok", region_code="US", tier_name="Google AI Pro")
        found = quota_from_record(record("a@x.com", raw_tier=""), previous)
        assert found is not None
        self.assertEqual(found.quota.region_code, "US")
        self.assertEqual(found.quota.tier_name, "Google AI Pro")

    def test_forbidden_and_banned_records_report_refusal_while_empty_is_ignored(self) -> None:
        forbidden = quota_from_record(record("a@x.com", is_forbidden=True))
        assert forbidden is not None
        self.assertEqual(forbidden.quota.status, "ineligible")

        banned = quota_from_record({**record("b@x.com", is_forbidden=True), "banned": True})
        assert banned is not None
        self.assertEqual(banned.quota.status, "banned")

        self.assertIsNone(quota_from_record(record("a@x.com", quota_groups=[])))
        self.assertIsNone(quota_from_record({"email": "a@x.com"}))


class FreshnessTest(unittest.TestCase):
    def test_answers_only_within_the_allowed_age(self) -> None:
        tools = write_tools(
            temp_dir(self), [record("new@x.com", age=60), record("old@x.com", age=3600)]
        )
        source = ToolsQuotaSource([tools])
        self.assertIsNotNone(source.lookup("NEW@x.com", NOW, AUTO_MAX_AGE_SECONDS))
        self.assertIsNone(source.lookup("old@x.com", NOW, AUTO_MAX_AGE_SECONDS))
        self.assertIsNone(source.lookup("missing@x.com", NOW, AUTO_MAX_AGE_SECONDS))
        self.assertIsNone(source.lookup("new@x.com", NOW - 600, FORCED_MAX_AGE_SECONDS))


class RefreshFromToolsTest(unittest.TestCase):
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

    def _known_models(self, *emails: str) -> None:
        catalog = ModelCatalog.load(self.catalog_path)
        for email in emails:
            models = [Model("neon", "Gemini 4 Neon"), Model("flash", "Gemini 3.8 Flash")]
            catalog.record(email, models, NOW)
        catalog.save()

    def _refresh(self, tools: Path, *, force: bool = False) -> mock.Mock:
        usage = mock.Mock(side_effect=AssertionError("agy should not have been started"))
        with mock.patch.object(refresh, "query_usage", usage):
            refresh.refresh_stale(
                self.store,
                ["a@x.com", "b@x.com"],
                force=force,
                cache_path=self.cache_path,
                catalog_path=self.catalog_path,
                clock=lambda: NOW,
                tools=ToolsQuotaSource([tools]),
            )
        return usage

    def test_recent_answers_are_recorded_without_starting_agy(self) -> None:
        self._known_models("a@x.com", "b@x.com")
        tools = write_tools(self.tmp / "t", [record("a@x.com", age=90), record("b@x.com")])
        self._refresh(tools, force=True)
        cache = UsageCache.load(self.cache_path)
        entry = cache.get("a@x.com")
        assert entry is not None
        self.assertEqual(entry.latest.at, NOW - 90)  # dated when Antigravity Tools fetched it
        self.assertEqual(entry.latest.quota.status, "ok")

    def test_a_newer_failed_probe_does_not_hide_a_real_answer(self) -> None:
        self._known_models("a@x.com", "b@x.com")
        cache = UsageCache.load(self.cache_path)
        for email in ("a@x.com", "b@x.com"):
            cache.record(email, AccountQuota("timeout"), NOW - 10)
        cache.save()
        tools = write_tools(self.tmp / "t", [record("a@x.com"), record("b@x.com")])
        # Forced: a timeout this recent is otherwise still within its retry backoff.
        self._refresh(tools, force=True)
        entry = UsageCache.load(self.cache_path).get("a@x.com")
        assert entry is not None
        self.assertEqual(entry.latest.quota.status, "ok")

    def test_stale_answers_or_a_due_model_list_still_start_agy(self) -> None:
        self._known_models("a@x.com")  # b@x.com has no model list yet
        tools = write_tools(self.tmp / "t", [record("a@x.com", age=3600), record("b@x.com")])
        with self.assertRaises(AssertionError):
            self._refresh(tools)


if __name__ == "__main__":
    unittest.main()
