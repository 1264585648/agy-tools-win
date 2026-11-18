"""What the desktop app shows about the accounts: login, rotation membership and quota."""

from __future__ import annotations

from pathlib import Path

from agylib.accounts import (
    AccountError,
    AccountStore,
    RotationPool,
    load_accounts,
    load_rotation_pool,
    parse_login,
)
from agylib.paths import ACCOUNTS_FILE, MANUAL_ONLY_FILE, QUOTA_CACHE
from agylib.usage_cache import UsageCache

JsonObject = dict[str, object]


def _auth_method(raw: str) -> str:
    try:
        return parse_login(raw).auth_method
    except AccountError:
        return ""


def _quota(cache: UsageCache, email: str, now: float) -> JsonObject:
    entry = cache.get(email)
    if entry is None:
        return {"state": "unknown"}
    view = cache.views([email], now)[email]
    data: JsonObject = {
        "state": view.quota.status,
        "checked_at": entry.latest.at,
        "buckets": {
            key: {"pct": bucket.pct, "reset": bucket.reset}
            for key, bucket in view.quota.buckets.items()
        },
    }
    if view.quota.message:
        data["message"] = view.quota.message
    if view.stale_for is not None and view.failure is not None:
        # The newest probe failed; the numbers above are the last good ones.
        data["stale_for"] = view.stale_for
        data["failure"] = view.failure.status
    return data


def _shared_models(cache: UsageCache, emails: list[str], now: float) -> dict[str, list[str]]:
    """The models that share each family's limits, as the accounts' last answers list them."""
    shared: dict[str, list[str]] = {}
    for email in emails:
        if cache.get(email) is None:
            continue
        for family, names in cache.views([email], now)[email].quota.members.items():
            known = shared.setdefault(family, [])
            known += [name for name in names if name not in known]
    return shared


def _account(
    store: AccountStore, cache: UsageCache, pool: RotationPool, email: str, now: float
) -> JsonObject:
    backup = store.backup_raw(email)
    return {
        "email": email,
        "auth_method": _auth_method(backup) if backup else "",
        "has_login": backup is not None,
        "in_rotation": email not in pool.manual_only,
        "quota": _quota(cache, email, now),
    }


def snapshot(
    store: AccountStore,
    now: float,
    accounts_file: Path = ACCOUNTS_FILE,
    manual_only_file: Path = MANUAL_ONLY_FILE,
    cache_path: Path = QUOTA_CACHE,
) -> JsonObject:
    """Every listed account in list order, the account the slot holds right now and `groups`:
    the models that share each family's limits."""
    pool = load_rotation_pool(accounts_file, manual_only_file)
    cache = UsageCache.load(cache_path)
    try:
        slot_email = store.current_email()
    except AccountError:
        slot_email = None
    emails = load_accounts(accounts_file)
    return {
        "slot_email": slot_email,
        "accounts": [_account(store, cache, pool, email, now) for email in emails],
        "groups": _shared_models(cache, emails, now),
    }
