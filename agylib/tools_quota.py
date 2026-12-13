"""Quota that Antigravity Tools has already fetched, so a refresh need not start agy.

Antigravity Tools (when installed and running) refreshes every account's quota on its own
schedule by calling Cloud Code directly, and keeps the answer in `accounts/<id>.json` as
`quota.quota_groups`: the very groups agy's `/usage` reports. Starting agy costs tens of
seconds on a machine whose antivirus scans its large binary, so a fresh enough answer
from Antigravity Tools is taken instead, dated when Antigravity Tools fetched it.

[INPUT]
- agylib.discovery::Places (POS: 账号发现)
- agylib.quota::AccountQuota, parse_usage (POS: 额度模型与解析)
[OUTPUT]
- ToolsQuota: 一个账号在 Antigravity Tools 里的额度及其获取时间
- ToolsQuotaSource: 按邮箱读取（每次刷新只扫描一遍数据目录）
- quota_from_record: 把一条账号记录转换为 AccountQuota
[POS] 外部额度来源。读取 Antigravity Tools 已查好的额度，免去启动 agy。
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from agylib.discovery import Places
from agylib.quota import BANNED_REFUSAL, AccountQuota, parse_usage

# Antigravity Tools refreshes every 15 minutes by default.
AUTO_MAX_AGE_SECONDS = 20 * 60
# "Refresh now" should show current numbers, so only a very recent answer will do.
FORCED_MAX_AGE_SECONDS = 5 * 60


@dataclass(frozen=True)
class ToolsQuota:
    quota: AccountQuota
    fetched_at: float  # seconds since the epoch


def quota_from_record(
    record: Mapping[str, object], previous: AccountQuota | None = None
) -> ToolsQuota | None:
    """The account's quota as agy's /usage would report it; None when there is none usable."""
    quota = record.get("quota")
    if not isinstance(quota, dict):
        return None
    fetched = quota.get("last_updated")
    if isinstance(fetched, bool) or not isinstance(fetched, int | float):
        return None
    raw_tier = quota.get("raw_tier")
    tier_id = raw_tier if isinstance(raw_tier, str) and raw_tier else ""
    base_tier = {
        "tier_id": tier_id or (previous.tier_id if previous else ""),
        "tier_name": previous.tier_name if previous and not tier_id else "",
        "region_code": previous.region_code if previous else "",
    }
    reason_text = " ".join(
        str(v)
        for v in (
            record.get("banned_reason"),
            record.get("banned_code"),
            quota.get("forbidden_reason"),
        )
        if isinstance(v, str)
    )
    if record.get("banned") or (quota.get("is_forbidden") and BANNED_REFUSAL.search(reason_text)):
        return ToolsQuota(AccountQuota("banned", **base_tier), float(fetched))
    if record.get("validation_blocked") or quota.get("is_forbidden"):
        verify = record.get("validation_url")
        return ToolsQuota(
            AccountQuota(
                "ineligible",
                message=verify if isinstance(verify, str) else "",
                **base_tier,
            ),
            float(fetched),
        )
    groups = quota.get("quota_groups")
    if not isinstance(groups, list) or not groups:
        return None
    report = {
        "command": {
            "data": {
                "groups": [
                    {
                        "name": group.get("display_name"),
                        "description": group.get("description", ""),
                        "buckets": group.get("buckets"),
                    }
                    for group in groups
                    if isinstance(group, dict)
                ]
            }
        }
    }
    usage = parse_usage(json.dumps(report))
    if usage is None:
        return None
    raw_tier = quota.get("raw_tier")
    tier_id = raw_tier if isinstance(raw_tier, str) and raw_tier else ""
    return ToolsQuota(
        AccountQuota(
            "ok",
            usage.buckets(),
            usage.members,
            # Antigravity Tools knows the tier but neither its display name nor the region.
            tier_id=tier_id or (previous.tier_id if previous else ""),
            tier_name=previous.tier_name if previous and not tier_id else "",
            region_code=previous.region_code if previous else "",
        ),
        float(fetched),
    )


class ToolsQuotaSource:
    """Reads Antigravity Tools' account files once, then answers per e-mail."""

    def __init__(self, tools_dirs: Sequence[Path] | None = None) -> None:
        self._tools_dirs = tools_dirs
        self._records: dict[str, Mapping[str, object]] | None = None

    def _load(self) -> dict[str, Mapping[str, object]]:
        if self._records is None:
            dirs = self._tools_dirs if self._tools_dirs is not None else Places.locate().tools_dirs
            records: dict[str, Mapping[str, object]] = {}
            for directory in dirs:
                for path in sorted((directory / "accounts").glob("*.json")):
                    try:
                        record = json.loads(path.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        continue
                    email = record.get("email") if isinstance(record, dict) else None
                    if isinstance(email, str) and email:
                        records[email.lower()] = record
            self._records = records
        return self._records

    def lookup(
        self, email: str, now: float, max_age: float, previous: AccountQuota | None = None
    ) -> ToolsQuota | None:
        """The account's quota when Antigravity Tools fetched it within `max_age` seconds."""
        record = self._load().get(email.lower())
        found = quota_from_record(record, previous) if record is not None else None
        if found is None or not 0 <= now - found.fetched_at <= max_age:
            return None
        return found
