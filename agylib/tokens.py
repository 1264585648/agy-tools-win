"""Refresh tokens (RT): show them, export them, and add accounts from them.

A saved login is a slot value whose `token.refresh_token` is what a sign-in grant really
is: whoever holds it can use the account. So tokens are read only when the user asks for
them, one command at a time, and are never part of the account snapshot.

The export file is a JSON array of `{"email", "refresh_token"}` objects. Antigravity Tools
reads that shape when it imports accounts, and so does `import_tokens`. Import also takes
Antigravity Tools' own account records (`token.refresh_token`) and plain text with the
tokens one per line, which is what people paste.

[INPUT]
- agylib.accounts::AccountError, AccountStore, load_accounts, parse_login
  (POS: 钥匙串槽位与账号仓库)
- agylib.discovery::slot_value_from_tools (POS: 账号发现)
- agylib.errors::UserFacingError (POS: 面向用户的错误)
- agylib.google_api::GoogleNetworkError, OAuthRefusedError, Transport, refresh_access_token
  (POS: Google 直连)
- agylib.roster::add_account (POS: 账号名单编辑)
[OUTPUT]
- TokenError: 读取 / 导出 / 导入令牌失败
- account_tokens: 指定账号的刷新令牌
- export_tokens: 把刷新令牌写成可导入的 JSON 文件
- parse_token_text / import_tokens: 解析粘贴的令牌并作为账号导入
[POS] 刷新令牌。按需查看、导出账号的刷新令牌，或从刷新令牌添加账号。
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from agylib import roster
from agylib.accounts import AccountError, AccountStore, load_accounts, parse_login
from agylib.discovery import slot_value_from_tools
from agylib.errors import UserFacingError
from agylib.google_api import (
    GoogleNetworkError,
    OAuthRefusedError,
    Transport,
    refresh_access_token,
)

USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
# Google refresh tokens: "1//" then base64url text. Long enough to never match prose.
_TOKEN = re.compile(r"1//[A-Za-z0-9_\-]{20,}")
_MAX_IMPORT = 200
_PARALLEL = 8


class TokenError(UserFacingError):
    """Tokens could not be read, written or used."""


@dataclass(frozen=True)
class AccountToken:
    email: str
    refresh_token: str
    auth_method: str

    def to_json(self) -> dict[str, str]:
        return {
            "email": self.email,
            "refresh_token": self.refresh_token,
            "auth_method": self.auth_method,
        }


def _saved_login(store: AccountStore, email: str) -> str | None:
    """The account's saved login; the live slot when that is who is signed in."""
    raw = store.backup_raw(email)
    if raw:
        return raw
    slot = store.slot_raw()
    try:
        if slot and parse_login(slot).email.lower() == email.lower():
            return slot
    except AccountError:
        return None
    return None


def account_tokens(
    store: AccountStore, emails: Sequence[str], accounts_file: Path
) -> list[AccountToken]:
    """The refresh token of each account in `emails` (every account when it is empty)."""
    pool = load_accounts(accounts_file)
    by_lower = {email.lower(): email for email in pool}
    unknown = [email for email in emails if email.lower() not in by_lower]
    if unknown:
        raise TokenError(f"账号 {unknown[0]} 不在账号列表中")
    found: list[AccountToken] = []
    for email in [by_lower[email.lower()] for email in emails] or pool:
        raw = _saved_login(store, email)
        if raw is None:
            continue
        try:
            login = parse_login(raw)
        except AccountError:
            continue
        if login.refresh_token:
            found.append(AccountToken(email, login.refresh_token, login.auth_method))
    return found


def export_tokens(tokens: Sequence[AccountToken], out: Path) -> int:
    """Write `tokens` to `out` as JSON (default) or one RT per line for `.txt`."""
    if not tokens:
        raise TokenError("所选账号没有可导出的刷新令牌")
    if out.suffix.lower() == ".txt":
        body = "\n".join(token.refresh_token for token in tokens)
    else:
        body = json.dumps(
            [{"email": token.email, "refresh_token": token.refresh_token} for token in tokens],
            ensure_ascii=False,
            indent=2,
        )
    staged = out.with_name(f".{out.name}.tmp")
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        staged.write_text(body + "\n", encoding="utf-8")
        staged.replace(out)
    except OSError as exc:
        staged.unlink(missing_ok=True)
        raise TokenError("导出文件没有写成功，请换一个位置再试", str(exc)) from exc
    return len(tokens)


def _from_json(payload: object) -> list[str]:
    """Refresh tokens inside exported / Antigravity Tools JSON, in order."""
    records = payload if isinstance(payload, list) else [payload]
    if isinstance(payload, dict) and isinstance(payload.get("accounts"), list):
        records = payload["accounts"]
    found: list[str] = []
    for record in records:
        if isinstance(record, str):
            found.append(record)
            continue
        if not isinstance(record, dict):
            continue
        token = record.get("refresh_token")
        nested = record.get("token")
        if not isinstance(token, str) and isinstance(nested, dict):
            token = nested.get("refresh_token")
        if isinstance(token, str):
            found.append(token)
    return found


def parse_token_text(text: str) -> list[str]:
    """Distinct refresh tokens in pasted text: a JSON export or tokens anywhere in plain text."""
    stripped = text.strip()
    candidates: list[str] = []
    if stripped[:1] in ("[", "{"):
        try:
            candidates = _from_json(json.loads(stripped))
        except ValueError:
            candidates = []
    if not candidates:
        candidates = _TOKEN.findall(stripped)
    cleaned = [token.strip() for token in candidates if token.strip()]
    return list(dict.fromkeys(cleaned))


def _jwt_email(id_token: str) -> str:
    parts = id_token.split(".")
    if len(parts) < 2:
        return ""
    body = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        claims = json.loads(base64.urlsafe_b64decode(body))
    except (binascii.Error, ValueError):
        return ""
    email = claims.get("email") if isinstance(claims, dict) else None
    return email if isinstance(email, str) else ""


def _userinfo_email(transport: Transport, access_token: str) -> str:
    reply = transport.get(USERINFO_URL, {"Authorization": f"Bearer {access_token}"})
    payload = reply.json()
    email = payload.get("email") if reply.ok and isinstance(payload, dict) else None
    return email if isinstance(email, str) else ""


@dataclass(frozen=True)
class ImportOutcome:
    """One pasted token: who it turned out to be, or why it could not be used."""

    token_hint: str  # the token's last characters, enough to tell which line failed
    email: str = ""
    is_new: bool = False
    error: str = ""

    def to_json(self) -> dict[str, object]:
        return {
            "token_hint": self.token_hint,
            "email": self.email,
            "is_new": self.is_new,
            "error": self.error,
        }


def _hint(token: str) -> str:
    return f"…{token[-6:]}"


@dataclass(frozen=True)
class _Resolved:
    """A pasted token after asking Google about it: its login, or why there is none."""

    token: str
    email: str = ""
    raw: str = ""
    error: str = ""


def _resolve(token: str, transport: Transport) -> _Resolved:
    """Network only (safe to run in parallel): exchange the token and find out whose it is."""
    try:
        access = refresh_access_token(transport, token)
    except OAuthRefusedError:
        return _Resolved(token, error="令牌已失效或被撤销")
    except GoogleNetworkError:
        return _Resolved(token, error="连不上 Google，请检查网络或代理")
    try:
        email = _jwt_email(access.id_token) or _userinfo_email(transport, access.token)
    except GoogleNetworkError:
        email = ""
    if not email:
        return _Resolved(token, error="Google 没有返回这个令牌所属的邮箱")
    record = {
        "email": email,
        "token": {
            "access_token": access.token,
            "refresh_token": token,
            "expires_in": max(1, int(access.expires_at - time.time())),
            "expiry_timestamp": int(access.expires_at),
        },
    }
    raw = slot_value_from_tools(record)
    if raw is None:
        return _Resolved(token, error="令牌内容不完整")
    return _Resolved(token, email=email, raw=raw)


def _save(found: _Resolved, store: AccountStore, accounts_file: Path) -> ImportOutcome:
    if found.error:
        return ImportOutcome(_hint(found.token), error=found.error)
    # Keep the spelling the pool already uses for this address.
    pool = {email.lower(): email for email in load_accounts(accounts_file)}
    email = pool.get(found.email.lower(), found.email)
    store.write_backup(email, found.raw)
    is_new = roster.add_account(email, accounts_file)
    return ImportOutcome(_hint(found.token), email=email, is_new=is_new)


def import_tokens(
    tokens: Sequence[str],
    store: AccountStore,
    accounts_file: Path,
    transport_factory: Callable[[], Transport] = Transport.from_settings,
) -> list[ImportOutcome]:
    """Save every usable token as an account (replacing that account's older login)."""
    if not tokens:
        raise TokenError("没有找到刷新令牌：请粘贴以 1// 开头的令牌，或导出的 JSON")
    if len(tokens) > _MAX_IMPORT:
        raise TokenError(f"一次最多导入 {_MAX_IMPORT} 个令牌")
    transport = transport_factory()
    # Google is asked in parallel so a large paste finishes well inside the app's time limit;
    # the credential store and the account list are written one at a time afterwards.
    with ThreadPoolExecutor(max_workers=_PARALLEL) as pool:
        resolved = list(pool.map(lambda token: _resolve(token, transport), tokens))
    return [_save(found, store, accounts_file) for found in resolved]
