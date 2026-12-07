"""Refreshing the stale part of the quota cache and of the per-account model catalog.

agy reads its login from the keychain slot when it starts, so accounts are probed one at a
time by putting each login into the slot. Each probe holds the slot lock only for its own
duration and always puts the original login back; a background run steps aside whenever
someone interactive (starting a session) is waiting for the slot. An account's model list is
fetched in the same slot window as its quota, so it costs no extra switch.

[INPUT]
- agylib.accounts::AccountError, AccountStore, email_of (POS: 钥匙串槽位与账号仓库)
- agylib.catalog::Model, ModelCatalog, parse_models (POS: 每账号模型清单)
- agylib.cloud_relay::CloudMeta (POS: Cloud Code 旁路采集)
- agylib.cloudcode::DirectAnswer, DirectQuotaSource (POS: 直连额度来源)
- agylib.paths::MODELS_CACHE, QUOTA_CACHE (POS: 文件路径常量)
- agylib.probe::AbortCheck, AgyResult, query_models, query_usage (POS: agy 探测运行)
- agylib.quota::AccountQuota, parse_usage, REGION_REFUSAL, VERIFY_URL
  (POS: 额度模型与解析)
- agylib.termination::exit_on_termination (POS: 终止信号处理)
- agylib.tools_quota::ToolsQuotaSource (POS: 外部额度来源)
- agylib.usage_cache::needs_probe, UsageCache (POS: 额度缓存)
[OUTPUT]
- refresh_stale: 刷新过期的额度与清单
- probe_account / probe_token: 在给定登录下探测额度（前者附带探测时看到的 Cloud Code 元数据）
- models_from_meta: 从探测时的元数据得到可选模型清单，免去再跑一次 agy models
- quota_from_result / models_from_result: 把运行结果判定为额度状态与模型清单
- RefreshYieldedError: 刷新为让出槽位而中止
[POS] 额度与清单刷新。先并发直连 Cloud Code 取额度与清单（不占槽位）；
      直连无法判定的账号再逐个在槽位切换里用 agy 探测。结果即时落盘，过程可被让出。
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from agylib.accounts import AccountError, AccountStore, email_of
from agylib.catalog import Model, ModelCatalog, parse_models
from agylib.cloud_relay import CloudMeta
from agylib.cloudcode import DirectAnswer, DirectQuotaSource
from agylib.paths import MODELS_CACHE, QUOTA_CACHE
from agylib.probe import AbortCheck, AgyResult, query_models, query_usage
from agylib.quota import BANNED_REFUSAL, REGION_REFUSAL, VERIFY_URL, AccountQuota, parse_usage
from agylib.termination import exit_on_termination
from agylib.tools_quota import AUTO_MAX_AGE_SECONDS, FORCED_MAX_AGE_SECONDS, ToolsQuotaSource
from agylib.usage_cache import UsageCache, needs_probe

# Answers that prove the network reaches Google: failures next to them are worth a retry.
_REACHED_GOOGLE = frozenset({"ok", "banned", "ineligible", "unsupported_region"})
_REGION_REFUSAL, _VERIFY_URL = REGION_REFUSAL, VERIFY_URL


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
    if BANNED_REFUSAL.search(result.stderr):
        return AccountQuota(
            "banned", tier_id=tier_id, tier_name=tier_name, region_code=region_code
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


def probe_account(
    store: AccountStore, token: str | None, abort: AbortCheck | None = None
) -> tuple[AccountQuota, CloudMeta | None]:
    """Quota of the account behind `token`, with what the probe saw of Cloud Code.

    The token is left in the slot; the caller holds the lock and restores the slot.
    Raises RefreshYieldedError when `abort` fires mid-probe.
    """
    if not token:
        return AccountQuota("no_keychain"), None
    try:
        store.write_slot(token)
    except AccountError as exc:
        return AccountQuota("error", message=exc.for_journal()), None
    result = query_usage(abort=abort)
    if result.outcome == "yielded":
        raise RefreshYieldedError
    return quota_from_result(result), result.meta


def probe_token(
    store: AccountStore, token: str | None, abort: AbortCheck | None = None
) -> AccountQuota:
    """Quota of the account behind `token` (see probe_account)."""
    return probe_account(store, token, abort)[0]


def models_from_meta(meta: CloudMeta | None) -> list[Model] | None:
    """The selectable models agy fetched during a probe: `agy models` without a second run."""
    if meta is None or not meta.agent_models:
        return None
    tags = meta.model_tags
    return [Model(model_id, name, tags.get(model_id, "")) for model_id, name in meta.agent_models]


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
        tools: ToolsQuotaSource | None = None,
        direct: DirectQuotaSource | None = None,
    ) -> None:
        self._tools = tools
        self._direct = direct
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
        return _should_fetch_models(self._catalog, email, entry.latest.quota.members, now)

    def probe(self, emails: Sequence[str], *, retry: bool) -> dict[str, AccountQuota]:
        results = self._from_cloud(emails, retry=retry)
        rest = [email for email in emails if email not in results]
        decided = len(emails) - len(rest)
        for position, email in enumerate(rest, decided + 1):
            if self._on_progress is not None:
                self._on_progress(Progress(position, len(emails), email, retry))
            quota = None if retry else self._from_tools(email)
            if quota is None:
                quota = self._probe_one(email, retry=retry)
            if quota is not None:
                results[email] = quota
        return results

    def _from_cloud(self, emails: Sequence[str], *, retry: bool) -> dict[str, AccountQuota]:
        """Answers Cloud Code gave directly, recorded as they arrive; no agy, no slot switch.

        Accounts it left undecided (or the network down) are for agy to probe.
        """
        if self._direct is None or not emails:
            return {}
        logins = self._logins(emails)
        started = self._clock()
        done: list[str] = []

        def arrived(email: str, answer: DirectAnswer | None) -> None:
            if answer is None:
                return  # left for agy, which reports its own progress
            done.append(email)
            if self._on_progress is not None:
                self._on_progress(Progress(len(done), len(emails), email, retry))
            self._record_direct(email, answer, started)

        answers = self._direct.fetch_many(logins, arrived)
        return {email: answer.quota for email, answer in answers.items()}

    def _logins(self, emails: Sequence[str]) -> dict[str, str]:
        """Each account's saved login, read without the slot lock (nothing is written)."""
        live = self._store.slot_raw()
        live_email = email_of(live) if live else ""
        logins: dict[str, str] = {}
        for email in emails:
            raw = live if live and email == live_email else self._store.backup_raw(email)
            if raw:
                logins[email] = raw
        return logins

    def _record_direct(self, email: str, answer: DirectAnswer, started: float) -> None:
        with self._store.locked(on_wait=self._announce_wait, background=self._background):
            self._cache.absorb(UsageCache.load(self._cache.path))
            entry = self._cache.get(email)
            if entry is not None and entry.latest.at > started:
                return  # another process recorded a newer answer while this one was asked
            self._cache.record(email, answer.quota, self._clock())
            self._cache.retain(self._accounts)
            self._cache.save()
            models = models_from_meta(answer.meta)
            if answer.quota.status == "ok" and models is not None:
                self._catalog.absorb(ModelCatalog.load(self._catalog.path))
                self._catalog.record(email, models, self._clock(), answer.meta.default_model)
                self._catalog.retain(self._accounts)
                self._catalog.save()

    def _from_tools(self, email: str) -> AccountQuota | None:
        """Antigravity Tools' recent answer for the account, recorded without starting agy.

        None when there is none, or when the model list is due as well: one agy run then
        learns both.
        """
        if self._tools is None:
            return None
        entry, now = self._cache.get(email), self._clock()
        known = entry.good if entry is not None and entry.good is not None else None
        previous = known.quota if known is not None else None
        max_age = FORCED_MAX_AGE_SECONDS if self._force else AUTO_MAX_AGE_SECONDS
        found = self._tools.lookup(email, now, max_age, previous)
        if found is None or _should_fetch_models(self._catalog, email, found.quota.members, now):
            return None
        with self._store.locked(on_wait=self._announce_wait, background=self._background):
            self._cache.absorb(UsageCache.load(self._cache.path))
            entry = self._cache.get(email)
            newest = entry.latest if entry is not None else None
            if newest is not None and not newest.quota.failed and newest.at >= found.fetched_at:
                return newest.quota  # an answer at least as new is already recorded
            # A newer failure (a timeout, say) does not outweigh a real answer.
            self._cache.record(email, found.quota, found.fetched_at)
            self._cache.retain(self._accounts)
            self._cache.save()
        return found.quota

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
                quota, meta = probe_account(self._store, token, abort)
                # Saved per account so an interrupted run keeps what it already learned, and
                # before the model fetch so that one being cut short cannot lose the quota.
                self._cache.record(email, quota, self._clock())
                self._cache.retain(self._accounts)
                self._cache.save()
                if quota.status == "ok":
                    self._learn_models(email, quota, meta, abort)
            finally:
                if self._store.slot_raw() != original:
                    self._store.write_slot(original)
            return quota

    def _learn_models(
        self, email: str, quota: AccountQuota, meta: CloudMeta | None, abort: AbortCheck | None
    ) -> None:
        """Record which models the account may select, when that is due.

        The usage probe normally saw agy fetch the list already; only when it did not is
        `agy models` run, which on a slow machine costs as much again as the probe.
        A failed fetch says nothing about the quota just read; it only schedules a retry.
        """
        if not _should_fetch_models(self._catalog, email, quota.members, self._clock()):
            return
        models = models_from_meta(meta)
        if models is None:
            result = query_models(abort)
            if result.outcome == "yielded":
                raise RefreshYieldedError
            meta = result.meta
            models = models_from_result(result)
        default_model = meta.default_model if meta is not None else ""
        self._catalog.record(email, models, self._clock(), default_model)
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
    tools: ToolsQuotaSource | None = None,
    direct: DirectQuotaSource | None = None,
) -> UsageCache:
    """Probe the accounts whose cached answer is out of date; returns the updated cache.

    Accounts whose model list is missing or a day old are asked for it during the same probe.
    When probing a subset of accounts, pass `retain_accounts` with the full roster so cached
    entries for other accounts are preserved.

    With `tools`, an account Antigravity Tools has checked recently is taken from there
    instead of starting agy (see agylib.tools_quota). With `direct`, every due account is first
    asked of Cloud Code itself, in parallel (see agylib.cloudcode); agy only probes the rest.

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
        tools=tools,
        direct=direct,
    )
    targets = [a for a in accounts if run.is_due(a)]
    if not targets:
        return cache
    with exit_on_termination():
        first_pass = run.probe(targets, retry=False)
        if retry_emails := _retry_candidates(first_pass):
            run.probe(retry_emails, retry=True)
    return cache
