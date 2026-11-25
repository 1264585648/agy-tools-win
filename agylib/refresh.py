"""Refreshing the stale part of the quota cache and of the per-account model catalog.

agy reads its login from the keychain slot when it starts, so accounts are probed one at a
time by putting each login into the slot. Each probe holds the slot lock only for its own
duration and always puts the original login back; a background run steps aside whenever
someone interactive (starting a session) is waiting for the slot. An account's model list is
fetched in the same slot window as its quota, so it costs no extra switch.

[INPUT]
- agylib.accounts::AccountError, AccountStore, email_of (POS: 钥匙串槽位与账号仓库)
- agylib.catalog::Model, ModelCatalog, parse_models (POS: 每账号模型清单)
- agylib.paths::MODELS_CACHE, QUOTA_CACHE (POS: 文件路径常量)
- agylib.probe::AbortCheck, AgyResult, query_models, query_usage (POS: agy 探测运行)
- agylib.quota::AccountQuota, parse_usage (POS: 额度模型与解析)
- agylib.termination::exit_on_termination (POS: 终止信号处理)
- agylib.usage_cache::needs_probe, UsageCache (POS: 额度缓存)
[OUTPUT]
- refresh_stale: 刷新过期的额度与清单
- probe_token: 在给定登录下探测额度
- quota_from_result / models_from_result: 把运行结果判定为额度状态与模型清单
- RefreshYieldedError: 刷新为让出槽位而中止
[POS] 额度与清单刷新。逐账号在同一次槽位切换里探测额度并按需取模型清单，结果即时落盘，过程可被让出。
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from agylib.accounts import AccountError, AccountStore, email_of
from agylib.catalog import Model, ModelCatalog, parse_models
from agylib.paths import MODELS_CACHE, QUOTA_CACHE
from agylib.probe import AbortCheck, AgyResult, query_models, query_usage
from agylib.quota import AccountQuota, parse_usage
from agylib.termination import exit_on_termination
from agylib.usage_cache import UsageCache, needs_probe

# Answers that prove the network reaches Google: failures next to them are worth a retry.
_REACHED_GOOGLE = frozenset({"ok", "ineligible", "unsupported_region"})
# How Google's refusal for an unserved location reads in agy's error output.
_REGION_REFUSAL = re.compile(r"not (?:currently )?available in your location")
# Google account verification link sometimes returned with "not eligible".
_VERIFY_URL = re.compile(r"https://accounts\.google\.com/[^\s\"'\\]+")


class Progress(NamedTuple):
    position: int
    total: int
    email: str
    retry: bool


ProgressCallback = Callable[[Progress], None]


def quota_from_result(result: AgyResult) -> AccountQuota:
    """Interpret how `agy /usage` ended."""
    meta = result.meta
    tier_id = meta.tier_id if meta is not None else ""
    tier_name = meta.tier_name if meta is not None else ""
    region_code = meta.region_code if meta is not None else ""
    if result.outcome == "oauth_prompt":
        return AccountQuota(
            "auth_failed", tier_id=tier_id, tier_name=tier_name, region_code=region_code
        )
    if result.outcome == "timeout":
        return AccountQuota(
            "timeout", tier_id=tier_id, tier_name=tier_name, region_code=region_code
        )
    if result.code == 0:
        usage = parse_usage(result.stdout)
        return (
            AccountQuota(
                "ok",
                usage.buckets(),
                usage.members,
                tier_id=tier_id,
                tier_name=tier_name,
                region_code=region_code,
            )
            if usage
            else AccountQuota(
                "parse_err", tier_id=tier_id, tier_name=tier_name, region_code=region_code
            )
        )
    lowered = result.stderr.lower()
    # The location refusal also says "not eligible", so it has to be recognised first.
    if _REGION_REFUSAL.search(lowered):
        return AccountQuota(
            "unsupported_region", tier_id=tier_id, tier_name=tier_name, region_code=region_code
        )
    if "not eligible" in lowered:
        verify_match = _VERIFY_URL.search(result.stderr)
        return AccountQuota(
            "ineligible",
            message=verify_match.group(0) if verify_match else "",
            tier_id=tier_id,
            tier_name=tier_name,
            region_code=region_code,
        )
    return AccountQuota(
        "error",
        message=" ".join(result.stderr.split()),
        tier_id=tier_id,
        tier_name=tier_name,
        region_code=region_code,
    )


def models_from_result(result: AgyResult) -> list[Model] | None:
    """The models `agy models` listed, or None when it did not get to list any."""
    if result.outcome != "exited" or result.code != 0:
        return None
    tags = result.meta.model_tags if result.meta is not None else None
    return parse_models(result.stdout, tags=tags) or None


def _catalog_misses_members(
    catalog_models: Sequence[Model] | None, members: Mapping[str, tuple[str, ...]] | None
) -> bool:
    """Whether quota reports models in its members that the catalog does not yet know."""
    if not members or not catalog_models:
        return False
    catalog_names = {m.name.lower() for m in catalog_models}
    for group_members in members.values():
        for member in group_members:
            m_lower = member.lower()
            if not any(m_lower in c_name for c_name in catalog_names):
                return True
    return False


def _should_fetch_models(
    catalog: ModelCatalog,
    email: str,
    members: Mapping[str, tuple[str, ...]] | None,
    now: float,
) -> bool:
    """Whether an account's model list is missing, due for retry, expired, or out of sync."""
    listing = catalog._listings.get(email)
    if listing is not None and listing.failures > 0:
        return catalog.needs_fetch(email, now)
    if catalog.needs_fetch(email, now):
        return True
    return _catalog_misses_members(catalog.models(email), members)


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
        catalog: ModelCatalog,
        accounts: Sequence[str],
        *,
        retain_accounts: Sequence[str] | None = None,
        asked_at: float,
        force: bool,
        background: bool,
        on_progress: ProgressCallback | None,
        on_wait: Callable[[], None] | None,
        clock: Callable[[], float],
    ) -> None:
        self._store = store
        self._cache = cache
        self._catalog = catalog
        self._accounts = retain_accounts if retain_accounts is not None else accounts
        self._asked_at = asked_at
        self._force = force
        self._background = background
        self._on_progress = on_progress
        self._on_wait = on_wait
        self._clock = clock
        self._announced = False

    def is_due(self, email: str) -> bool:
        """Whether the account's quota is out of date, or it is reachable but lacks a model list."""
        entry, now = self._cache.get(email), self._clock()
        if needs_probe(entry, now, self._asked_at, self._force):
            return True
        if entry is None or entry.latest.quota.status != "ok":
            return False
        return _should_fetch_models(
            self._catalog, email, entry.latest.quota.members, now
        )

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
            self._catalog.absorb(ModelCatalog.load(self._catalog.path))
            if not retry and not self.is_due(email):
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
                # Saved per account so an interrupted run keeps what it already learned, and
                # before the model fetch so that one being cut short cannot lose the quota.
                self._cache.record(email, quota, self._clock())
                self._cache.retain(self._accounts)
                self._cache.save()
                if quota.status == "ok":
                    self._learn_models(email, quota, abort)
            finally:
                if self._store.slot_raw() != original:
                    self._store.write_slot(original)
            return quota

    def _learn_models(self, email: str, quota: AccountQuota, abort: AbortCheck | None) -> None:
        """Ask the account now in the slot which models it may select, when that is due.

        A failed fetch says nothing about the quota just read; it only schedules a retry.
        """
        if not _should_fetch_models(
            self._catalog, email, quota.members, self._clock()
        ):
            return
        result = query_models(abort)
        if result.outcome == "yielded":
            raise RefreshYieldedError
        default_model = result.meta.default_model if result.meta is not None else ""
        self._catalog.record(email, models_from_result(result), self._clock(), default_model)
        self._catalog.retain(self._accounts)
        self._catalog.save()


def refresh_stale(
    store: AccountStore,
    accounts: Sequence[str],
    *,
    retain_accounts: Sequence[str] | None = None,
    force: bool = False,
    requested_at: float | None = None,
    on_progress: ProgressCallback | None = None,
    on_wait: Callable[[], None] | None = None,
    background: bool = False,
    cache_path: Path = QUOTA_CACHE,
    catalog_path: Path = MODELS_CACHE,
    clock: Callable[[], float] = time.time,
) -> UsageCache:
    """Probe the accounts whose cached answer is out of date; returns the updated cache.

    Accounts whose model list is missing or a day old are asked for it during the same probe.
    When probing a subset of accounts, pass `retain_accounts` with the full roster so cached
    entries for other accounts are preserved.

    `requested_at` is when the caller decided a refresh was needed (default: now). Whatever
    another process probed since then counts as done. A `background` run raises
    RefreshYieldedError when an interactive caller needs the slot; what it learned is kept.
    """
    asked_at = clock() if requested_at is None else requested_at
    cache = UsageCache.load(cache_path)
    run = _Run(
        store,
        cache,
        ModelCatalog.load(catalog_path),
        accounts,
        retain_accounts=retain_accounts,
        asked_at=asked_at,
        force=force,
        background=background,
        on_progress=on_progress,
        on_wait=on_wait,
        clock=clock,
    )
    targets = [a for a in accounts if run.is_due(a)]
    if not targets:
        return cache
    with exit_on_termination():
        first_pass = run.probe(targets, retry=False)
        if retry_emails := _retry_candidates(first_pass):
            run.probe(retry_emails, retry=True)
    return cache
