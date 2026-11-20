"""Shared setup of the refresh_stale tests: scripted agy answers, one keychain, temp caches.

Every account starts with a fresh model list, so tests about quota alone never see a fetch;
the tests about the lists clear what they need.
"""

from __future__ import annotations

import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

from agylib import refresh
from agylib.accounts import AccountStore
from agylib.catalog import Model, ModelCatalog, parse_models
from agylib.probe import AbortCheck, AgyResult
from agylib.quota import AccountQuota
from agylib.refresh import ProgressCallback
from agylib.usage_cache import UsageCache
from tests.probe_results import GOOD, MODELS_OK, STANDARD_LIST
from tests.support import ACCOUNTS, FakeKeychain, make_token

NOW = 50_000.0
A, B, C = ACCOUNTS
STANDARD_MODELS: tuple[Model, ...] = tuple(parse_models(STANDARD_LIST))


class RefreshHarness(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.cache_path = self.tmp / "cache" / "quota_cache.json"
        self.catalog_path = self.tmp / "cache" / "models.json"
        self.lock_path = self.tmp / "slot.lock"
        self.keychain = FakeKeychain()
        self.keychain.seed(ACCOUNTS, live=A)
        self.store = AccountStore(self.keychain, self.lock_path)
        self.live_raw = make_token(A, access="live")
        self.now = NOW
        # What each account's probes answer, in order; anything unscripted succeeds.
        self.script: dict[str, list[AgyResult | BaseException]] = {}
        self.models_script: dict[str, list[AgyResult | BaseException]] = {}
        self.calls: list[tuple[str | None, str | None]] = []
        # Every agy run in order, as (what was asked, account in the slot).
        self.runs: list[tuple[str, str | None]] = []
        self.model_aborts: list[AbortCheck | None] = []
        self._seed_catalog(*ACCOUNTS)
        # Whatever a test forgets to hand to refresh_stale must never reach the real agy.
        patcher = mock.patch.object(refresh, "query_models", side_effect=self._models)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _query(self, abort: AbortCheck | None = None) -> AgyResult:
        email = self.store.current_email()
        self.calls.append((email, self.store.slot_raw()))
        self.runs.append(("usage", email))
        queue = self.script.get(email or "")
        step = queue.pop(0) if queue else GOOD
        if isinstance(step, BaseException):
            raise step
        return step

    def _models(self, abort: AbortCheck | None = None) -> AgyResult:
        email = self.store.current_email()
        self.runs.append(("models", email))
        self.model_aborts.append(abort)
        queue = self.models_script.get(email or "")
        step = queue.pop(0) if queue else MODELS_OK
        if isinstance(step, BaseException):
            raise step
        return step

    @property
    def probed(self) -> list[str | None]:
        return [email for email, _ in self.calls]

    @property
    def listed(self) -> list[str | None]:
        """Accounts whose model list was asked for, in order."""
        return [email for what, email in self.runs if what == "models"]

    def _seed_cache(self, **entries: tuple[AccountQuota, float]) -> None:
        cache = UsageCache(path=self.cache_path)
        for name, (quota, at) in entries.items():
            cache.record(f"{name}@x.com", quota, at)
        cache.save()

    def _seed_settled_quota(self, at: float = NOW - 5) -> None:
        """Every account has a good quota from `at`."""
        ok = refresh.quota_from_result(GOOD)
        self._seed_cache(a=(ok, at), b=(ok, at), c=(ok, at))

    def _seed_catalog(self, *emails: str, at: float = NOW - 5) -> None:
        """Leave exactly `emails` with a list that was fetched at `at`."""
        catalog = ModelCatalog(path=self.catalog_path)
        for email in emails:
            catalog.record(email, STANDARD_MODELS, at)
        catalog.save()

    def _refresh(
        self,
        accounts: list[str] | None = None,
        *,
        force: bool = False,
        requested_at: float | None = None,
        on_progress: ProgressCallback | None = None,
        on_wait: Callable[[], None] | None = None,
        background: bool = False,
    ) -> UsageCache:
        with mock.patch.object(refresh, "query_usage", side_effect=self._query):
            return refresh.refresh_stale(
                self.store,
                accounts or ACCOUNTS,
                force=force,
                requested_at=requested_at,
                on_progress=on_progress,
                on_wait=on_wait,
                background=background,
                cache_path=self.cache_path,
                catalog_path=self.catalog_path,
                clock=lambda: self.now,
            )

    def _status(self, cache: UsageCache, email: str) -> tuple[str, int]:
        entry = cache.get(email)
        assert entry is not None
        return entry.latest.quota.status, entry.failures
