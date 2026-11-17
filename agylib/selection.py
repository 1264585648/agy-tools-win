"""Choosing the account to move a session to when the current one is out of quota."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal, NamedTuple

from agylib.accounts import AccountStore
from agylib.quota import BUCKET_KEYS, AccountQuota
from agylib.refresh import probe_token
from agylib.usage_cache import UsageCache

Family = Literal["gemini", "claude"]

# An account must have at least this much left in every bucket of the model family
# to be worth switching to (same threshold agyq uses to flag an account as low).
MIN_GOOD_PCT = 20

_FAMILY_KEYS: dict[Family, tuple[str, ...]] = {"gemini": ("gw", "g5"), "claude": ("cw", "c5")}


class Choice(NamedTuple):
    email: str
    pct: int


def family_of(model_name: str) -> Family | None:
    """Quota family a model draws from; None when the name is unfamiliar."""
    name = model_name.lower()
    if "gemini" in name:
        return "gemini"
    if "claude" in name or "gpt" in name:
        return "claude"
    return None


def score(quota: AccountQuota, family: Family | None) -> int:
    """Smallest remaining share across the family's buckets; -1 if unusable or unknown.

    An unfamiliar model is judged by all four buckets, the conservative choice.
    """
    if quota.status != "ok":
        return -1
    keys = _FAMILY_KEYS[family] if family else BUCKET_KEYS
    pcts = [quota.buckets[key].pct if key in quota.buckets else -1 for key in keys]
    return -1 if min(pcts) < 0 else min(pcts)


def rank(
    accounts: Sequence[str],
    exclude: str,
    cached: Mapping[str, AccountQuota],
    family: Family | None,
) -> list[str]:
    """Candidates ordered by last-known quota, best first (cache order only saves probes)."""

    def cached_score(email: str) -> int:
        quota = cached.get(email)
        return max(score(quota, family), 0) if quota else 0

    return sorted((a for a in accounts if a != exclude), key=lambda a: -cached_score(a))


def pick_account(
    store: AccountStore, accounts: Sequence[str], current: str, family: Family | None
) -> Choice | None:
    """First account that live-probes above MIN_GOOD_PCT, else the best one with any quota.

    Caller holds the slot lock; the slot is left at the last probed account.
    """
    known = UsageCache.load().last_known()
    best: Choice | None = None
    for email in rank(accounts, current, known, family):
        pct = score(probe_token(store, store.backup_raw(email)), family)
        if pct >= MIN_GOOD_PCT:
            return Choice(email, pct)
        if pct > 0 and (best is None or pct > best.pct):
            best = Choice(email, pct)
    return best
