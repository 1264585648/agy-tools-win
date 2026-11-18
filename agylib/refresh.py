"""Refreshing the stale part of the quota cache.

agy reads its login from the keychain slot when it starts, so accounts are probed one at a
time by putting each login into the slot. Each probe holds the slot lock only for its own
duration and always puts the original login back; a background run steps aside whenever
someone interactive (starting a session) is waiting for the slot.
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
from agylib.probe import AbortCheck, UsageResult, query_usage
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


class RefreshYielded(Exception):  # noqa: N818 - a signal, not an error
    """The run stopped because an interactive caller needs the slot; it can resume later."""


def probe_token(
    store: AccountStore, token: str | None, abort: AbortCheck | None = None
) -> AccountQuota:
    """Quota of the account behind `token`.

    The token is left in the slot; the caller holds the lock and restores the slot.
    Raises RefreshYielded when `abort` fires mid-probe.
    """
    if not token:
        return AccountQuota("no_keychain")
    try:
        store.write_slot(token)
    except AccountError as exc:
        return AccountQuota("error", message=str(exc))
    result = query_usage(abort=abort)
    if result.outcome == "yielded":
        raise RefreshYielded
    return quota_from_result(result)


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
    """Probes accounts one by one and records each answer the moment it arrives."""

    def __init__(
        self,
        store: AccountStore,
        cache: UsageCache,
        accounts: Sequence[str],
        *,
        asked_at: float,
        force: bool,
        background: bool,
        on_progress: ProgressCallback | None,
        on_wait: Callable[[], None] | None,
        clock: Callable[[], float],
    ) -> None:
        self._store = store
        self._cache = cache
        self._accounts = accounts
        self._asked_at = asked_at
        self._force = force
        self._background = background
        self._on_progress = on_progress
        self._on_wait = on_wait
        self._clock = clock
        self._announced = False

    def probe(self, emails: Sequence[str], *, retry: bool) -> dict[str, AccountQuota]:
        results: dict[str, AccountQuota] = {}
        for position, email in enumerate(emails, 1):
            if self._on_progress is not None:
                self._on_progress(Progress(position, len(emails), email, retry))
            if (quota := self._probe_one(email, retry=retry)) is not None:
                results[email] = quota
        return results

    def _announce_wait(self) -> None:
        if not self._announced and self._on_wait is not None:
            self._announced = True
            self._on_wait()

    def _probe_one(self, email: str, *, retry: bool) -> AccountQuota | None:
        """The account's new quota; None when another process answered while this one waited."""
        with self._store.locked(on_wait=self._announce_wait, background=self._background):
            # Others may have refreshed while this run waited for the lock: decide only now.
            self._cache.absorb(UsageCache.load(self._cache.path))
            entry = self._cache.get(email)
            if not retry and not needs_probe(entry, self._clock(), self._asked_at, self._force):
                return None
            original = self._store.slot_raw()
            if original is None:
                raise AccountError("not signed in")
            token = original if email == email_of(original) else self._store.backup_raw(email)
            try:
                abort = self._store.contended if self._background else None
                quota = probe_token(self._store, token, abort)
            finally:
                if self._store.slot_raw() != original:
                    self._store.write_slot(original)
            # Saved per account so an interrupted run keeps what it already learned.
            self._cache.record(email, quota, self._clock())
            self._cache.retain(self._accounts)
            self._cache.save()
            return quota


def refresh_stale(
    store: AccountStore,
    accounts: Sequence[str],
    *,
    force: bool = False,
    requested_at: float | None = None,
    on_progress: ProgressCallback | None = None,
    on_wait: Callable[[], None] | None = None,
    background: bool = False,
    cache_path: Path = QUOTA_CACHE,
    clock: Callable[[], float] = time.time,
) -> UsageCache:
    """Probe the accounts whose cached answer is out of date; returns the updated cache.

    `requested_at` is when the caller decided a refresh was needed (default: now). Whatever
    another process probed since then counts as done. A `background` run raises
    RefreshYielded when an interactive caller needs the slot; what it learned is kept.
    """
    asked_at = clock() if requested_at is None else requested_at
    cache = UsageCache.load(cache_path)
    targets = [a for a in accounts if needs_probe(cache.get(a), clock(), asked_at, force)]
    if not targets:
        return cache
    run = _Run(
        store,
        cache,
        accounts,
        asked_at=asked_at,
        force=force,
        background=background,
        on_progress=on_progress,
        on_wait=on_wait,
        clock=clock,
    )
    with _exit_on_termination():
        first_pass = run.probe(targets, retry=False)
        if retry_emails := _retry_candidates(first_pass):
            run.probe(retry_emails, retry=True)
    return cache
