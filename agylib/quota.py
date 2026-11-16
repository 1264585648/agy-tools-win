"""Per-account quota: probing `agy /usage`, parsing its table, and the on-disk cache."""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, NamedTuple, cast, get_args

from agylib.accounts import AccountError, AccountStore, email_of
from agylib.paths import AGY_BIN, QUOTA_CACHE, QUOTA_GEMINI_DIR, REAL_GEMINI_DIR

CACHE_TTL_SECONDS = 600
PROBE_TIMEOUT_SECONDS = 25
# Gemini/Claude(+GPT) x Weekly/Five-hour, the four buckets `/usage` reports.
BUCKET_KEYS = ("gw", "g5", "cw", "c5")

Status = Literal["ok", "no_keychain", "ineligible", "parse_err", "error"]
UsageRow = tuple[str, str, str, str]
ProgressCallback = Callable[[int, int, str], None]

_STATUSES: frozenset[str] = frozenset(get_args(Status))


@dataclass(frozen=True)
class Bucket:
    pct: int = -1
    reset: str = ""


@dataclass(frozen=True)
class AccountQuota:
    status: Status
    buckets: Mapping[str, Bucket] = field(default_factory=dict)
    message: str = ""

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


class UsageResult(NamedTuple):
    code: int
    stdout: str
    stderr: str


def prepare_quota_dir() -> None:
    """Create the probe's private gemini dir and reuse the real installation id there."""
    target = QUOTA_GEMINI_DIR / "antigravity-cli"
    target.mkdir(parents=True, exist_ok=True)
    installation_id = target / "installation_id"
    if not installation_id.exists():
        with contextlib.suppress(OSError):
            shutil.copyfile(REAL_GEMINI_DIR / "antigravity-cli/installation_id", installation_id)


def query_usage(timeout_sec: int = PROBE_TIMEOUT_SECONDS) -> UsageResult:
    """Run `agy -p /usage` for whichever account is in the slot."""
    prepare_quota_dir()
    cmd = [
        str(AGY_BIN),
        "--gemini_dir",
        str(QUOTA_GEMINI_DIR),
        "-p",
        "/usage",
        "--print-timeout",
        f"{timeout_sec}s",
    ]
    # TERM=dumb keeps agy away from the controlling terminal's settings.
    env = {**os.environ, "TERM": "dumb"}
    try:
        res = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=env,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return UsageResult(-1, "", "Timeout expired")
    except (OSError, UnicodeDecodeError) as exc:
        return UsageResult(-1, "", str(exc))
    return UsageResult(res.returncode, res.stdout, res.stderr)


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
    result = query_usage()
    if result.code == 0:
        rows = parse_usage(result.stdout)
        return AccountQuota("ok", buckets_from_rows(rows)) if rows else AccountQuota("parse_err")
    lowered = result.stderr.lower()
    if "not eligible" in lowered or "not available in your location" in lowered:
        return AccountQuota("ineligible")
    return AccountQuota("error", message=result.stderr.strip())


def refresh_all(
    store: AccountStore, accounts: list[str], on_progress: ProgressCallback | None = None
) -> dict[str, AccountQuota]:
    """Probe every account, then put the original login back into the slot."""
    with store.locked():
        original = store.slot_raw()
        if original is None:
            raise AccountError("not signed in")
        live_email = email_of(original)
        results: dict[str, AccountQuota] = {}
        try:
            for index, email in enumerate(accounts, 1):
                if on_progress is not None:
                    on_progress(index, len(accounts), email)
                token = original if email == live_email else store.backup_raw(email)
                results[email] = probe_token(store, token)
        finally:
            store.write_slot(original)
    return results


def read_cache(path: Path = QUOTA_CACHE) -> tuple[float, dict[str, AccountQuota]] | None:
    """Cached (timestamp, quotas) regardless of age; None if absent or unreadable."""
    try:
        content: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(content, dict):
        return None
    timestamp, data = content.get("timestamp"), content.get("data")
    if not isinstance(timestamp, int | float) or not isinstance(data, dict):
        return None
    quotas: dict[str, AccountQuota] = {}
    for email, entry in data.items():
        quota = AccountQuota.from_json(entry)
        if quota is None:
            return None
        quotas[email] = quota
    return float(timestamp), quotas


def load_fresh_cache(
    path: Path = QUOTA_CACHE, now: float | None = None
) -> tuple[dict[str, AccountQuota], int] | None:
    """Cached quotas younger than the TTL, with their age in seconds."""
    cached = read_cache(path)
    if cached is None:
        return None
    age = (time.time() if now is None else now) - cached[0]
    return (cached[1], int(age)) if age < CACHE_TTL_SECONDS else None


def save_cache(
    quotas: Mapping[str, AccountQuota], timestamp: float, path: Path = QUOTA_CACHE
) -> None:
    """Atomic replace, so a concurrent reader never sees a half-written file."""
    payload = {"timestamp": timestamp, "data": {k: v.to_json() for k, v in quotas.items()}}
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)
