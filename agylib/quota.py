"""Quota model and the parser for the table `agy /usage` prints."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, cast, get_args

# Gemini/Claude(+GPT) x Weekly/Five-hour, the four buckets `/usage` reports.
BUCKET_KEYS = ("gw", "g5", "cw", "c5")

Status = Literal["ok", "no_keychain", "ineligible", "parse_err", "auth_failed", "timeout", "error"]
UsageRow = tuple[str, str, str, str]

_STATUSES: frozenset[str] = frozenset(get_args(Status))
# Outcomes that say nothing about the account itself: the network, agy or its login
# misbehaved. The previous answer stays the best one known, and trying again is worthwhile.
FAILED_STATUSES: frozenset[str] = frozenset({"parse_err", "auth_failed", "timeout", "error"})


@dataclass(frozen=True)
class Bucket:
    pct: int = -1
    reset: str = ""


@dataclass(frozen=True)
class AccountQuota:
    status: Status
    buckets: Mapping[str, Bucket] = field(default_factory=dict)
    message: str = ""

    @property
    def failed(self) -> bool:
        return self.status in FAILED_STATUSES

    def to_json(self) -> dict[str, object]:
        data: dict[str, object] = {
            key: {"pct": bucket.pct, "reset": bucket.reset} for key, bucket in self.buckets.items()
        }
        data["status"] = self.status
        if self.message:
            data["msg"] = self.message
        return data

    @staticmethod
    def from_json(obj: object) -> AccountQuota | None:
        if not isinstance(obj, dict):
            return None
        status = obj.get("status")
        if not isinstance(status, str) or status not in _STATUSES:
            return None
        buckets: dict[str, Bucket] = {}
        for key in BUCKET_KEYS:
            raw = obj.get(key)
            if isinstance(raw, dict) and isinstance(raw.get("pct"), int):
                reset = raw.get("reset")
                buckets[key] = Bucket(raw["pct"], reset if isinstance(reset, str) else "")
        message = obj.get("msg")
        return AccountQuota(
            cast(Status, status), buckets, message if isinstance(message, str) else ""
        )


def parse_usage(raw_text: str) -> list[UsageRow]:
    """Rows of (model, window, "NN%", reset time) from the `/usage` table."""
    rows: list[UsageRow] = []
    for line in raw_text.splitlines():
        parts = line.split("\t") if "\t" in line else re.split(r"\s{2,}", line.strip())
        cols = [part.strip() for part in parts if part.strip()]
        if len(cols) == 4 and cols[2].endswith("%"):
            rows.append((cols[0], cols[1], cols[2], cols[3]))
    return rows


def buckets_from_rows(rows: list[UsageRow]) -> dict[str, Bucket]:
    buckets = {key: Bucket() for key in BUCKET_KEYS}
    for model, window, pct_text, reset in rows:
        try:
            pct = int(pct_text.rstrip("%"))
        except ValueError:
            pct = 0
        gemini = "gemini" in model.lower()
        weekly = "weekly" in window.lower()
        key = ("gw" if weekly else "g5") if gemini else ("cw" if weekly else "c5")
        buckets[key] = Bucket(pct, reset)
    return buckets
