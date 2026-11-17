"""Refreshing the stale part of the quota cache.

agy reads its login from the keychain slot when it starts, so accounts are probed one at a
time by putting each login into the slot. The whole run therefore holds the slot lock and
always puts the original login back.
"""

from __future__ import annotations

import contextlib
import signal
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from types import FrameType
from typing import NamedTuple

from agylib.accounts import AccountError, AccountStore, email_of
from agylib.paths import QUOTA_CACHE
from agylib.probe import UsageResult, query_usage
from agylib.quota import AccountQuota, buckets_from_rows, parse_usage
from agylib.usage_cache import UsageCache, needs_probe

# Answers that prove the network reaches Google: failures next to them are worth a retry.
_REACHED_GOOGLE = frozenset({"ok", "ineligible"})
_TERMINATION_SIGNALS = (signal.SIGTERM, signal.SIGHUP)


class Progress(NamedTuple):
    position: int
    total: int
    email: str
    retry: bool


ProgressCallback = Callable[[Progress], None]


def quota_from_result(result: UsageResult) -> AccountQuota:
    """Interpret how `agy /usage` ended."""
    if result.outcome == "oauth_prompt":
        return AccountQuota("auth_failed")
    if result.outcome == "timeout":
        return AccountQuota("timeout")
    if result.code == 0:
        rows = parse_usage(result.stdout)
        return AccountQuota("ok", buckets_from_rows(rows)) if rows else AccountQuota("parse_err")
    lowered = result.stderr.lower()
    if "not eligible" in lowered or "not available in your location" in lowered:
        return AccountQuota("ineligible")
    return AccountQuota("error", message=" ".join(result.stderr.split()))


def probe_token(store: AccountStore, token: str | None) -> AccountQuota:
    """Quota of the account behind `token`.

    The token is left in the slot; the caller holds the lock and restores the slot.
    """
    if not token:
        return AccountQuota("no_keychain")
    try:
        store.write_slot(token)
    except AccountError as exc:
        return AccountQuota("error", message=str(exc))
    return quota_from_result(query_usage())


@contextlib.contextmanager
def _exit_on_termination() -> Iterator[None]:
    """Make SIGTERM and SIGHUP raise SystemExit so `finally` blocks run.

    By default Python ends the process on the spot, which would leave the keychain slot
    holding whichever login was being probed.
    """
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def stop(signum: int, _frame: FrameType | None) -> None:
        raise SystemExit(128 + signum)

    previous = {sig: signal.signal(sig, stop) for sig in _TERMINATION_SIGNALS}
    try:
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler if handler is not None else signal.SIG_DFL)


def _retry_candidates(first_pass: Mapping[str, AccountQuota]) -> list[str]:
    """Accounts worth probing once more right away.

    When every probe of a multi-account run failed the network is down, and a retry would
    only double the wait; one account on its own gives no such evidence.
    """
    failed = [email for email, quota in first_pass.items() if quota.failed]
    reached = any(quota.status in _REACHED_GOOGLE for quota in first_pass.values())
    return failed if reached or len(first_pass) == 1 else []


class _Run:
    """Probes accounts through the slot and records each answer the moment it arrives."""

    def __init__(
        self,
        store: AccountStore,
        cache: UsageCache,
        original: str,
        on_progress: ProgressCallback | None,
        clock: Callable[[], float],
    ) -> None:
        self._store = store
        self._cache = cache
        self._original = original
        self._live_email = email_of(original)
        self._on_progress = on_progress
        self._clock = clock

    def probe(self, emails: Sequence[str], *, retry: bool) -> dict[str, AccountQuota]:
        results: dict[str, AccountQuota] = {}
        for position, email in enumerate(emails, 1):
            if self._on_progress is not None:
                self._on_progress(Progress(position, len(emails), email, retry))
            token = self._original if email == self._live_email else self._store.backup_raw(email)
            quota = probe_token(self._store, token)
            # Saved per account so an interrupted run keeps what it already learned.
            self._cache.record(email, quota, self._clock())
            self._cache.save()
            results[email] = quota
        return results


def _probe_through_slot(
    store: AccountStore,
    cache: UsageCache,
    targets: Sequence[str],
    on_progress: ProgressCallback | None,
    clock: Callable[[], float],
) -> None:
    original = store.slot_raw()
    if original is None:
        raise AccountError("not signed in")
    run = _Run(store, cache, original, on_progress, clock)
    with _exit_on_termination():
        try:
            first_pass = run.probe(targets, retry=False)
            if retry_emails := _retry_candidates(first_pass):
                run.probe(retry_emails, retry=True)
        finally:
            if store.slot_raw() != original:
                store.write_slot(original)


def refresh_stale(
    store: AccountStore,
    accounts: Sequence[str],
    *,
    force: bool = False,
    requested_at: float | None = None,
    on_progress: ProgressCallback | None = None,
    on_wait: Callable[[], None] | None = None,
    cache_path: Path = QUOTA_CACHE,
    clock: Callable[[], float] = time.time,
) -> UsageCache:
    """Probe the accounts whose cached answer is out of date; returns the updated cache.

    `requested_at` is when the caller decided a refresh was needed (default: now). Whatever
    another process probed since then counts as done.
    """
    asked_at = clock() if requested_at is None else requested_at
    with store.locked(on_wait=on_wait):
        # Another agyq may have refreshed while this one waited for the lock: decide only now.
        cache = UsageCache.load(cache_path)
        targets = [a for a in accounts if needs_probe(cache.get(a), clock(), asked_at, force)]
        if targets:
            _probe_through_slot(store, cache, targets, on_progress, clock)
            cache.retain(accounts)
            cache.save()
    return cache
