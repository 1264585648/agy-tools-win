"""refresh_stale and the model catalog: when lists are fetched, and what a failure may touch."""

from __future__ import annotations

import threading
import unittest

from agylib import refresh
from agylib.accounts import AccountStore
from agylib.catalog import CATALOG_TTL_SECONDS, ModelCatalog
from agylib.probe import AgyResult
from agylib.refresh import RefreshYieldedError
from agylib.usage_cache import UsageCache
from tests.probe_results import GOOD, LOCATION_REFUSAL, MODELS_OK, REAL_USAGE, STANDARD_LIST
from tests.refresh_harness import NOW, STANDARD_MODELS, A, B, C, RefreshHarness
from tests.support import ACCOUNTS

# The ways `agy models` can end without giving a list.
NO_LIST = {
    "timeout": AgyResult(-1, "", "查询超时", "timeout"),
    "browser login": AgyResult(-1, "", "login failed", "oauth_prompt"),
    "exit status": AgyResult(1, STANDARD_LIST, "error"),
    "empty output": AgyResult(0, "", ""),
}


class ModelsFromResultTest(unittest.TestCase):
    def test_a_list_comes_only_from_a_clean_exit_with_models_on_stdout(self) -> None:
        self.assertEqual(refresh.models_from_result(MODELS_OK), list(STANDARD_MODELS))
        for name, result in NO_LIST.items():
            with self.subTest(name):
                self.assertIsNone(refresh.models_from_result(result))


class FetchModelsTest(RefreshHarness):
    def _catalog(self) -> ModelCatalog:
        return ModelCatalog.load(self.catalog_path)

    def test_the_list_is_fetched_in_the_slot_window_of_the_quota_probe(self) -> None:
        self._seed_catalog()
        self._refresh()
        # One account at a time, quota then list, with that account's login in the slot.
        expected = [(what, email) for email in ACCOUNTS for what in ("usage", "models")]
        self.assertEqual(self.runs, expected)
        for email in ACCOUNTS:
            self.assertEqual(self._catalog().models(email), STANDARD_MODELS)
        self.assertEqual(self.store.slot_raw(), self.live_raw)

    def test_fresh_lists_are_left_alone_even_when_the_quota_is_forced(self) -> None:
        self._refresh(force=True)
        self.assertEqual((self.probed, self.listed), (ACCOUNTS, []))

    def test_a_list_a_day_old_is_fetched_again(self) -> None:
        self.now = NOW + CATALOG_TTL_SECONDS
        self._seed_settled_quota(at=self.now - 5)
        self._refresh()
        self.assertEqual((self.probed, self.listed), (ACCOUNTS, ACCOUNTS))

    def test_an_account_that_only_lacks_its_list_is_probed_for_it(self) -> None:
        self._seed_settled_quota()
        self._seed_catalog(A, B)
        self._refresh()
        self.assertEqual((self.probed, self.listed), ([C], [C]))

    def test_an_account_whose_quota_reveals_new_models_fetches_its_list(self) -> None:
        self._seed_settled_quota()
        self._seed_catalog(*ACCOUNTS)
        usage_g4 = REAL_USAGE.replace(
            "Models within this group: Gemini 3.8 Flash",
            "Models within this group: Gemini 4 Neon, Gemini 3.8 Flash",
        )
        self.script[A] = [AgyResult(0, usage_g4, "")]
        ok_g4 = refresh.quota_from_result(AgyResult(0, usage_g4, ""))
        ok = refresh.quota_from_result(GOOD)
        self._seed_cache(a=(ok_g4, NOW - 5), b=(ok, NOW - 5), c=(ok, NOW - 5))
        self._refresh()
        self.assertEqual((self.probed, self.listed), ([A], [A]))

    def test_a_failed_fetch_never_changes_the_quota(self) -> None:
        for name, result in NO_LIST.items():
            with self.subTest(name):
                self._seed_catalog(A, C)
                self.models_script[B] = [result]
                cache = self._refresh()
                self.assertEqual(self._status(cache, B), ("ok", 0))
                self.assertIsNone(self._catalog().models(B))

    def test_a_failed_fetch_keeps_the_older_list(self) -> None:
        self._seed_catalog(A, C)
        stale = ModelCatalog.load(self.catalog_path)
        stale.record(B, STANDARD_MODELS[:2], NOW - CATALOG_TTL_SECONDS - 1)
        stale.save()
        self.models_script[B] = [NO_LIST["timeout"]]
        self._refresh()
        self.assertEqual(self.listed, [B])
        self.assertEqual(self._catalog().models(B), STANDARD_MODELS[:2])

    def test_a_list_that_keeps_failing_is_asked_for_less_and_less_often(self) -> None:
        self._seed_settled_quota()
        self._seed_catalog(A, C)
        self.models_script[B] = [NO_LIST["timeout"]] * 10
        fetched_at: list[int] = []
        for second in range(0, 930, 30):  # a refresh every half minute
            self.now = NOW + second
            before = self.listed.count(B)
            self._refresh()
            if self.listed.count(B) > before:
                fetched_at.append(second)
        # Each failure doubles the wait: 60, 120, 240, 480 seconds.
        self.assertEqual(fetched_at, [0, 60, 180, 420, 900])
        # Probing B for its list never put its quota in doubt, nor touched the other accounts.
        self.assertEqual(self.probed.count(A) + self.probed.count(C), 0)

    def test_accounts_that_cannot_use_agy_are_neither_asked_nor_probed_again(self) -> None:
        self._seed_catalog(A, C)
        self.script[B] = [LOCATION_REFUSAL]
        self._refresh()
        self.assertEqual(self.listed, [])
        self.calls.clear()
        self._refresh()
        self.assertEqual(self.calls, [])

    def test_a_cut_short_fetch_keeps_the_quota_that_was_just_read(self) -> None:
        self._seed_catalog(B, C)
        self.models_script[A] = [AgyResult(-1, "", "", "yielded")]
        with self.assertRaises(RefreshYieldedError):
            self._refresh()
        self.assertEqual(self._status(UsageCache.load(self.cache_path), A), ("ok", 0))
        self.assertIsNone(self._catalog().models(A))
        self.assertEqual(self.store.slot_raw(), self.live_raw)

    def test_only_a_background_run_can_be_told_to_stop_the_fetch(self) -> None:
        self._seed_catalog()
        self._refresh(accounts=[A])
        self._seed_catalog()
        self.now += 1
        self._refresh(accounts=[A], background=True)
        self.assertIsNone(self.model_aborts[0])
        self.assertTrue(callable(self.model_aborts[1]))

    def test_lists_of_accounts_no_longer_configured_are_dropped(self) -> None:
        self._seed_catalog(B, C, "gone@x.com")
        self._refresh()
        self.assertIsNone(self._catalog().models("gone@x.com"))
        self.assertEqual(self._catalog().models(A), STANDARD_MODELS)

    def test_a_list_learned_by_another_process_while_waiting_is_not_fetched_again(self) -> None:
        self._seed_settled_quota()
        self._seed_catalog()
        other = AccountStore(self.keychain, self.lock_path)
        waiting = threading.Event()
        errors: list[BaseException] = []

        def waiting_refresh() -> None:
            try:
                self._refresh(on_wait=waiting.set)
            except BaseException as exc:  # a thread would otherwise swallow the failure
                errors.append(exc)

        worker = threading.Thread(target=waiting_refresh)
        with other.locked():
            worker.start()
            self.assertTrue(waiting.wait(5), "the refresh never found the lock taken")
            self.now = NOW + 2
            self._seed_catalog(*ACCOUNTS, at=NOW + 1)
        worker.join(10)
        self.assertFalse(worker.is_alive())
        self.assertEqual((errors, self.runs), ([], []))


if __name__ == "__main__":
    unittest.main()
