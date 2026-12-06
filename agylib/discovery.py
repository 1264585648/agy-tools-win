"""Account discovery: find agy logins already on this machine and offer them to the pool.

Looks in three kinds of places, located automatically on every run:

- the live agy slot (whoever is signed in right now);
- agy data directories (`~/.gemini` and any other `*gemini*` folder) that hold an
  `antigravity-cli/antigravity-oauth-token` file, which agy writes in slot format;
- Antigravity Tools data directories (`~/.antigravity_tools`, or any folder named like
  `*antigravity*` under the home, APPDATA or LOCALAPPDATA folders) with `accounts.json`
  and one `accounts/<id>.json` per account. Their tokens are issued to the same OAuth
  client agy uses, so they convert to slot values directly.

Extra folders can be named in AGY_DISCOVERY_DIRS (os.pathsep separated). Every login is
reduced to a slot value; the same e-mail found twice keeps the copy whose access token
expires last. Tokens never leave this module except into the account store.

[INPUT]
- agylib.accounts::AccountError, AccountStore, load_accounts, parse_login
  (POS: 钥匙串槽位与账号仓库)
- agylib.roster::add_account (POS: 账号名单)
- agylib.paths::ACCOUNTS_FILE, LEGACY_TOOLS_DIR, REAL_GEMINI_DIR (POS: 文件路径常量)
[OUTPUT]
- Found / Candidate: 发现的一份登录 / 按邮箱合并后的候选账号
- search_roots / find_tools_dirs / find_gemini_dirs: 自动定位数据目录
- discover: 列出候选账号（不含 token）
- import_accounts: 把选中的候选账号写入账号池
[POS] 账号发现。扫描本机已有的 agy 登录与 Antigravity Tools 账号库，供导入账号池。
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from agylib import roster
from agylib.accounts import AccountError, AccountStore, load_accounts, parse_login
from agylib.paths import ACCOUNTS_FILE, LEGACY_TOOLS_DIR, REAL_GEMINI_DIR

EXTRA_DIRS_ENV = "AGY_DISCOVERY_DIRS"
TOKEN_FILE = Path("antigravity-cli/antigravity-oauth-token")

SOURCE_SLOT = "agy 当前登录"
SOURCE_TOKEN_FILE = "agy 数据目录"
SOURCE_TOOLS = "Antigravity Tools"

STATUS_NEW = "new"
STATUS_IN_POOL = "in_pool"
STATUS_BLOCKED = "blocked"

_DEFAULT_EXPIRES_IN = 3599
_ISO = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d+))?(Z|[+-]\d\d:\d\d)?$")


@dataclass(frozen=True)
class Found:
    """One login found somewhere, already in slot format."""

    email: str
    raw: str
    source: str
    location: str
    expires_at: float = 0.0
    blocked: str = ""  # why it must not be imported; "" when it may
    tier: str = ""


@dataclass(frozen=True)
class Candidate:
    """Everything found for one e-mail, as the app and the terminal show it."""

    email: str
    status: str
    reason: str = ""
    tier: str = ""
    sources: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, object]:
        return {
            "email": self.email,
            "status": self.status,
            "reason": self.reason,
            "tier": self.tier,
            "sources": self.sources,
            "locations": self.locations,
        }


# ---------------------------------------------------------------- locating folders


def search_roots(environ: Mapping[str, str] = os.environ, home: Path | None = None) -> list[Path]:
    """Folders whose direct children may be agy or Antigravity Tools data folders."""
    home = home or Path.home()
    roots = [home, home / "Library/Application Support", home / ".config"]
    roots += [Path(environ[name]) for name in ("APPDATA", "LOCALAPPDATA") if environ.get(name)]
    return _unique(root for root in roots if root.is_dir())


def _extra_dirs(environ: Mapping[str, str]) -> list[Path]:
    value = environ.get(EXTRA_DIRS_ENV, "")
    return [Path(part).expanduser() for part in value.split(os.pathsep) if part.strip()]


def _children(roots: Iterable[Path], word: str) -> list[Path]:
    found: list[Path] = []
    for root in roots:
        try:
            found += [p for p in root.iterdir() if word in p.name.lower() and p.is_dir()]
        except OSError:
            continue
    return found


def _is_tools_dir(path: Path) -> bool:
    return (path / "accounts.json").is_file() and (path / "accounts").is_dir()


def find_tools_dirs(roots: Sequence[Path], extra: Sequence[Path] = ()) -> list[Path]:
    candidates = [LEGACY_TOOLS_DIR, *extra, *_children(roots, "antigravity")]
    return _unique(path for path in candidates if _is_tools_dir(path))


def find_gemini_dirs(roots: Sequence[Path], extra: Sequence[Path] = ()) -> list[Path]:
    candidates = [REAL_GEMINI_DIR, *extra, *_children(roots, "gemini")]
    return _unique(path for path in candidates if (path / TOKEN_FILE).is_file())


def _unique(paths: Iterable[Path]) -> list[Path]:
    seen: set[str] = set()
    result: list[Path] = []
    for path in paths:
        key = os.path.normcase(str(path.resolve()))
        if key not in seen:
            seen.add(key)
            result.append(path)
    return result


# ---------------------------------------------------------------- reading logins


def parse_expiry(text: object) -> float:
    """Seconds since the epoch for agy's RFC 3339 expiry (up to 9 fraction digits)."""
    match = _ISO.match(text.strip()) if isinstance(text, str) else None
    if match is None:
        return 0.0
    base, fraction, zone = match.groups()
    zone = "+00:00" if zone in (None, "Z") else zone
    stamp = f"{base}.{(fraction or '0')[:6].ljust(6, '0')}{zone}"
    try:
        return datetime.fromisoformat(stamp).timestamp()
    except ValueError:
        return 0.0


def _from_slot_value(raw: str, source: str, location: str) -> Found | None:
    try:
        login = parse_login(raw)
        payload = json.loads(raw)
    except (AccountError, ValueError):
        return None
    if login.email == "unknown" or not login.refresh_token:
        return None
    token = payload.get("token") if isinstance(payload, dict) else None
    expiry = parse_expiry(token.get("expiry")) if isinstance(token, dict) else 0.0
    return Found(login.email, raw, source, location, expiry)


def from_slot(store: AccountStore) -> list[Found]:
    try:
        raw = store.slot_raw()
    except AccountError:
        return []
    found = _from_slot_value(raw, SOURCE_SLOT, "gemini:antigravity") if raw else None
    return [found] if found else []


def from_token_files(gemini_dirs: Sequence[Path]) -> list[Found]:
    found: list[Found] = []
    for directory in gemini_dirs:
        path = directory / TOKEN_FILE
        try:
            raw = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        item = _from_slot_value(raw, SOURCE_TOKEN_FILE, str(path))
        if item:
            found.append(item)
    return found


def _tools_block_reason(record: Mapping[str, object]) -> str:
    quota = record.get("quota")
    if record.get("banned") or (isinstance(quota, dict) and quota.get("is_forbidden")):
        return "账号已被封禁或停用"
    if record.get("disabled"):
        return "在 Antigravity Tools 里已停用"
    if record.get("validation_blocked"):
        return "需要先完成 Google 账号验证"
    return ""


def slot_value_from_tools(record: Mapping[str, object], writer_id: str = "") -> str | None:
    """agy's slot JSON for one Antigravity Tools account; None when it lacks a grant."""
    token = record.get("token")
    email = record.get("email")
    if not isinstance(token, dict) or not isinstance(email, str) or not email:
        return None
    refresh = token.get("refresh_token")
    if not isinstance(refresh, str) or not refresh:
        return None
    expiry_ts = token.get("expiry_timestamp")
    expiry = datetime.fromtimestamp(
        expiry_ts if isinstance(expiry_ts, int | float) else 0, tz=timezone.utc
    ).astimezone()
    value: dict[str, object] = {
        "token": {
            "access_token": token.get("access_token") or "",
            "token_type": "Bearer",
            "refresh_token": refresh,
            "expiry": expiry.isoformat(timespec="microseconds"),
            "expires_in": token.get("expires_in") or _DEFAULT_EXPIRES_IN,
        },
        "auth_method": "consumer",
        "id_token_email": email,
    }
    if writer_id:
        value["writer_id"] = writer_id
    return json.dumps(value, separators=(",", ":"))


def from_tools_dirs(tools_dirs: Sequence[Path], writer_id: str = "") -> list[Found]:
    found: list[Found] = []
    for directory in tools_dirs:
        for path in sorted((directory / "accounts").glob("*.json")):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(record, dict):
                continue
            raw = slot_value_from_tools(record, writer_id)
            if raw is None:
                continue
            token = record["token"]
            quota = record.get("quota")
            tier = quota.get("subscription_tier") if isinstance(quota, dict) else ""
            expires = token.get("expiry_timestamp")
            found.append(
                Found(
                    email=str(record["email"]),
                    raw=raw,
                    source=SOURCE_TOOLS,
                    location=str(path),
                    expires_at=float(expires) if isinstance(expires, int | float) else 0.0,
                    blocked=_tools_block_reason(record),
                    tier=tier if isinstance(tier, str) else "",
                )
            )
    return found


def _writer_id(store: AccountStore) -> str:
    """The id agy stamps on logins it writes; reused so imported ones look the same."""
    try:
        raw = store.slot_raw()
        payload = json.loads(raw) if raw else None
    except (AccountError, ValueError):
        return ""
    value = payload.get("writer_id") if isinstance(payload, dict) else None
    return value if isinstance(value, str) else ""


# ---------------------------------------------------------------- merging and importing


@dataclass(frozen=True)
class Places:
    """Where to look; `locate()` fills it in from this machine."""

    tools_dirs: list[Path]
    gemini_dirs: list[Path]

    @staticmethod
    def locate(environ: Mapping[str, str] = os.environ) -> Places:
        roots, extra = search_roots(environ), _extra_dirs(environ)
        return Places(find_tools_dirs(roots, extra), find_gemini_dirs(roots, extra))


def find_all(store: AccountStore, places: Places) -> list[Found]:
    return [
        *from_slot(store),
        *from_token_files(places.gemini_dirs),
        *from_tools_dirs(places.tools_dirs, _writer_id(store)),
    ]


def _best(items: Sequence[Found]) -> Found:
    usable = [item for item in items if not item.blocked]
    return max(usable or items, key=lambda item: item.expires_at)


def merge(found: Sequence[Found], pool: Iterable[str]) -> list[tuple[Candidate, Found]]:
    """One candidate per e-mail (pool order first, then alphabetical) with its best login."""
    in_pool = {email.lower() for email in pool}
    groups: dict[str, list[Found]] = {}
    for item in found:
        groups.setdefault(item.email.lower(), []).append(item)
    merged: list[tuple[Candidate, Found]] = []
    for key in sorted(groups):
        items = groups[key]
        best = _best(items)
        if key in in_pool:
            status, reason = STATUS_IN_POOL, ""
        elif best.blocked:
            status, reason = STATUS_BLOCKED, best.blocked
        else:
            status, reason = STATUS_NEW, ""
        candidate = Candidate(
            email=best.email,
            status=status,
            reason=reason,
            tier=next((item.tier for item in items if item.tier), ""),
            sources=sorted({item.source for item in items}),
            locations=sorted({item.location for item in items}),
        )
        merged.append((candidate, best))
    return merged


def discover(
    store: AccountStore | None = None,
    places: Places | None = None,
    accounts_file: Path = ACCOUNTS_FILE,
) -> list[Candidate]:
    store = store or AccountStore()
    places = places or Places.locate()
    merged = merge(find_all(store, places), load_accounts(accounts_file))
    return [candidate for candidate, _ in merged]


def import_accounts(
    emails: Sequence[str] | None,
    store: AccountStore | None = None,
    places: Places | None = None,
    accounts_file: Path = ACCOUNTS_FILE,
) -> list[str]:
    """Save the chosen discovered candidates (all non-pooled ones when `emails` is None)."""
    store = store or AccountStore()
    places = places or Places.locate()
    wanted = None if emails is None else {email.lower() for email in emails}
    imported: list[str] = []
    with store.locked():
        merged = merge(find_all(store, places), load_accounts(accounts_file))
        for candidate, best in merged:
            if candidate.status == STATUS_IN_POOL:
                continue
            if wanted is not None and candidate.email.lower() not in wanted:
                continue
            store.write_backup(candidate.email, best.raw)
            roster.add_account(candidate.email, accounts_file)
            imported.append(candidate.email)
    return imported
