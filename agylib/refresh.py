"""Refreshing the stale part of the quota cache.

agy reads its login from the keychain slot when it starts, so accounts are probed one at a
time by putting each login into the slot. Each probe holds the slot lock only for its own
duration and always puts the original login back; a background run steps aside whenever
someone interactive (starting a session) is waiting for the slot.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from agylib.accounts import AccountError, AccountStore, email_of
from agylib.paths import QUOTA_CACHE
from agylib.probe import AbortCheck, UsageResult, query_usage
from agylib.quota import AccountQuota, parse_usage
from agylib.termination import exit_on_termination
from agylib.usage_cache import UsageCache, needs_probe

# Answers that prove the network reaches Google: failures next to them are worth a retry.
_REACHED_GOOGLE = frozenset({"ok", "ineligible", "unsupported_region"})
# How Google's refusal for an unserved location reads in agy's error output.
_REGION_REFUSAL = re.compile(r"not (?:currently )?available in your location")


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
        usage = parse_usage(result.stdout)
        return (
            AccountQuota("ok", usage.buckets(), usage.members)
            if usage
            else AccountQuota("parse_err")
        )
    lowered = result.stderr.lower()
    # The location refusal also says "not eligible", so it has to be recognised first.
    if _REGION_REFUSAL.search(lowered):
        return AccountQuota("unsupported_region")
    if "not eligible" in lowered:
        return AccountQuota("ineligible")
    return AccountQuota("error", message=" ".join(result.stderr.split()))


class RefreshYieldedError(Exception):
    """The run stopped because an interactive caller needs the slot; it can resume later."""


def probe_token(
    store: AccountStore, token: str | None, abort: AbortCheck | None = None
) -> AccountQuota:
    """Quota of the account behind `token`.

    The token is left in the slot; the caller holds the lock and restores the slot.
    Raises RefreshYieldedError when `abort` fires mid-probe.
    """
    if not token:
        return AccountQuota("no_keychain")
    try:
        store.write_slot(token)
    except AccountError as exc:
        return AccountQuota("error", message=exc.for_journal())
    result = query_usage(abort=abort)
    if result.outcome == "yielded":
        raise RefreshYieldedError
    return quota_from_result(result)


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
                raise AccountError(
                    "agy 目前没有登录任何账号，暂时无法更新额度",
                    "the slot is empty, so there is no login to put back after probing",
                )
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
    RefreshYieldedError when an interactive caller needs the slot; what it learned is kept.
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
    with exit_on_termination():
        first_pass = run.probe(targets, retry=False)
        if retry_emails := _retry_candidates(first_pass):
            run.probe(retry_emails, retry=True)
    return cache
