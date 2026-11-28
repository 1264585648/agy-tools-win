"""Writing logins into Antigravity's desktop, IDE, keyring, fallback, and ACP stores.

Matches Antigravity Tools (`Antigravity-Manager`) across all client variants:
- SQLite `state.vscdb` (`antigravityUnifiedStateSync.*` + onboarding keys) for classic (<2.0
  and >=2.0 dual-write) and Antigravity IDE;
- OS secret store (`gemini:antigravity`) for Antigravity >= 2.0 and Antigravity IDE 2.6+;
- Local file fallbacks (`~/.gemini/jetski-standalone-oauth-token`, `oauth_creds.json`,
  `google_accounts.json`) without touching `antigravity-cli/antigravity-oauth-token`;
- Antigravity IDE Plugin (`~/.gemini/antigravity-acp/acp_token.json` & `settings.json`).

[INPUT]
- agylib.accounts::AccountStore (POS: 钥匙串槽位与账号仓库)
- agylib.google_api::_client (POS: Google OAuth 客户端参数)
- agylib.osapi::IS_WINDOWS (POS: 系统适配层)
- agylib.pbwire (POS: 协议缓冲编码)
[OUTPUT]
- IdeLogin: 注入客户端 / IDE / ACP 的登录信息
- inject_login: 把登录写进 state.vscdb（先备份）
- signed_in_email: state.vscdb 当前登录的邮箱
- write_keyring_slot: 写入系统凭据槽位（gemini:antigravity）
- write_file_credentials: 同步写入 ~/.gemini/ 降级文件凭据
- write_acp_credentials / read_acp_refresh_token: 读写 IDE 插件（ACP）凭据
[POS] 客户端与 IDE 登录注入。按 Antigravity Tools 的格式同步凭据到数据库、钥匙串与文件。
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import shutil
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from agylib import pbwire
from agylib.accounts import AccountStore
from agylib.google_api import TOKEN_URL, _client
from agylib.osapi import IS_WINDOWS

_PREFIX = "antigravityUnifiedStateSync."
_OAUTH_TOKEN = _PREFIX + "oauthToken"
_USER_STATUS = _PREFIX + "userStatus"
_ACCESS_TOKEN = _PREFIX + "accessToken"
_OAUTH_CREDENTIALS = _PREFIX + "oauthCredentials"
_ENTERPRISE_PREFS = _PREFIX + "enterprisePreferences"
_LAST_LOGIN_KEYS = ("jetski.onboarding.lastLoginUsername", "agy.onboarding.lastLoginUsername")
_GCP_TOS_KEYS = ("jetski.onboarding.lastLoginIsGcpTos", "agy.onboarding.lastLoginIsGcpTos")
# Older builds kept the user id here; a stale one breaks the conversation history.
_STALE_KEYS = ("jetskiStateSync.agentManagerInitState",)
BACKUP_SUFFIX = ".agy-backup"
_BUSY_TIMEOUT_SECONDS = 5.0
_KEYRING_PREFIX = "go-keyring-base64:"
_OAUTH_SCOPES = (
    "https://www.googleapis.com/auth/userinfo.email openid "
    "https://www.googleapis.com/auth/cloud-platform "
    "https://www.googleapis.com/auth/userinfo.profile"
)
_ACP_SCOPES = [
    "https://www.googleapis.com/auth/cloud-platform",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/aicode",
]


@dataclass(frozen=True)
class IdeLogin:
    email: str
    access_token: str
    refresh_token: str
    expiry: int  # seconds since the epoch
    id_token: str = ""
    is_gcp_tos: bool = False
    project_id: str = ""


def oauth_token_info(login: IdeLogin) -> bytes:
    """OAuthTokenInfo: 1 access, 2 type, 3 refresh, 4 Timestamp expiry, 5 id_token."""
    expiry = pbwire.varint_field(1, login.expiry) + pbwire.varint_field(2, 0)
    message = (
        pbwire.string_field(1, login.access_token)
        + pbwire.string_field(2, "Bearer")
        + pbwire.string_field(3, login.refresh_token)
        + pbwire.message_field(4, expiry)
    )
    if login.id_token:
        message += pbwire.string_field(5, login.id_token)
    return message


def _user_status(email: str) -> bytes:
    return pbwire.string_field(3, email) + pbwire.string_field(7, email)


def _string_value_payload(value: str) -> bytes:
    return pbwire.string_field(1, value)


@contextlib.contextmanager
def _connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(db_path, timeout=_BUSY_TIMEOUT_SECONDS)
    try:
        with connection:  # one transaction: all rows change, or none
            yield connection
    finally:
        connection.close()


def _read(connection: sqlite3.Connection, key: str) -> str | None:
    row = connection.execute("SELECT value FROM ItemTable WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    value = row[0]
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)


def _write(connection: sqlite3.Connection, key: str, value: str) -> None:
    connection.execute("INSERT OR REPLACE INTO ItemTable (key, value) VALUES (?, ?)", (key, value))


def _topic(connection: sqlite3.Connection, key: str) -> bytes:
    stored = _read(connection, key)
    return (pbwire.unb64(stored) or b"") if stored else b""


def _set_entry(connection: sqlite3.Connection, key: str, sentinel: str, row_value: str) -> None:
    topic = pbwire.replace_topic_entry(_topic(connection, key), sentinel, row_value)
    _write(connection, key, pbwire.b64(topic))


def _iso(expiry: int) -> str:
    return datetime.fromtimestamp(expiry, UTC).strftime("%Y-%m-%dT%H:%M:%S.000000Z")


def _refresh_credentials(connection: sqlite3.Connection, login: IdeLogin) -> None:
    """Point the newer `oauthCredentials` cache at the new login, keeping its other fields."""
    row = pbwire.topic_row(_topic(connection, _OAUTH_CREDENTIALS), "oauthToken")
    if row is None:
        return
    try:
        credentials = json.loads(row)
    except ValueError:
        return
    if not isinstance(credentials, dict):
        return
    updated = {
        **credentials,
        "access_token": login.access_token,
        "refresh_token": login.refresh_token,
        "expiry": _iso(login.expiry),
    }
    _set_entry(connection, _OAUTH_CREDENTIALS, "oauthToken", json.dumps(updated))


def inject_login(db_path: Path, login: IdeLogin) -> Path:
    """Sign the client/IDE database in as `login`; returns the backup taken first."""
    if not db_path.is_file():
        raise FileNotFoundError(db_path)
    backup = db_path.with_name(db_path.name + BACKUP_SUFFIX)
    shutil.copy2(db_path, backup)
    with _connect(db_path) as connection:
        token_info = pbwire.b64(oauth_token_info(login))
        _set_entry(connection, _OAUTH_TOKEN, "oauthTokenInfoSentinelKey", token_info)
        status = pbwire.topic_entry("userStatusSentinelKey", pbwire.b64(_user_status(login.email)))
        _write(connection, _USER_STATUS, pbwire.b64(status))
        if login.project_id.strip():
            pref = pbwire.topic_entry(
                "enterpriseGcpProjectId",
                pbwire.b64(_string_value_payload(login.project_id.strip())),
            )
            _write(connection, _ENTERPRISE_PREFS, pbwire.b64(pref))
        else:
            connection.execute("DELETE FROM ItemTable WHERE key = ?", (_ENTERPRISE_PREFS,))
        if _read(connection, _ACCESS_TOKEN) is not None:
            _set_entry(connection, _ACCESS_TOKEN, "tokenSentinelKey", login.access_token)
        _refresh_credentials(connection, login)
        _write(connection, "antigravityOnboarding", "true")
        for key in _LAST_LOGIN_KEYS:
            _write(connection, key, login.email)
        gcp_flag = "true" if login.is_gcp_tos else "false"
        for key in _GCP_TOS_KEYS:
            _write(connection, key, gcp_flag)
        for key in _STALE_KEYS:
            connection.execute("DELETE FROM ItemTable WHERE key = ?", (key,))
    return backup


def signed_in_email(db_path: Path) -> str:
    """The e-mail stored in `state.vscdb`; "" when unknown."""
    if not db_path.is_file():
        return ""
    try:
        connection = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)
    except sqlite3.Error:
        return ""
    try:
        status = pbwire.topic_row(_topic(connection, _USER_STATUS), "userStatusSentinelKey")
        payload = pbwire.unb64(status) if status else None
        for number, value, _raw in pbwire.fields(payload or b""):
            if number == 3 and isinstance(value, bytes):
                return value.decode("utf-8", "replace")
        return _read(connection, _LAST_LOGIN_KEYS[0]) or ""
    except (sqlite3.Error, pbwire.WireError):
        return ""
    finally:
        connection.close()


# ------------------------------------------------------------------ keyring & file fallbacks


def _slot_dict(login: IdeLogin) -> dict[str, object]:
    payload: dict[str, object] = {
        "token": {
            "access_token": login.access_token,
            "token_type": "Bearer",
            "refresh_token": login.refresh_token,
            "expiry": _iso(login.expiry),
            "expires_in": 3599,
        },
        "auth_method": "consumer",
        "id_token_email": login.email,
    }
    if login.id_token:
        payload["id_token"] = login.id_token
    return payload


def _encode_slot(payload: dict[str, object], *, force_b64: bool = False) -> str:
    text = json.dumps(payload, separators=(",", ":"))
    if force_b64 or not IS_WINDOWS:
        return _KEYRING_PREFIX + base64.b64encode(text.encode("utf-8")).decode("ascii")
    return text


def write_keyring_slot(store: AccountStore, login: IdeLogin) -> None:
    """Write `login` to the OS credential slot (`gemini:antigravity`) under the slot lock."""
    raw = _encode_slot(_slot_dict(login))
    with store.locked():
        store.write_slot(raw)


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def write_file_credentials(login: IdeLogin, gemini_dir: Path | None = None) -> None:
    """Sync `~/.gemini/jetski-standalone-oauth-token`, `oauth_creds.json`, `google_accounts.json`.

    Deliberately leaves `~/.gemini/antigravity-cli/antigravity-oauth-token` alone so CLI sessions
    keep their own file-based credentials.
    """
    target_dir = gemini_dir or (Path.home() / ".gemini")
    target_dir.mkdir(parents=True, exist_ok=True)

    standalone = json.dumps(_slot_dict(login), indent=2) + "\n"
    _write_atomic(target_dir / "jetski-standalone-oauth-token", standalone)

    creds: dict[str, object] = {
        "access_token": login.access_token,
        "refresh_token": login.refresh_token,
        "token_type": "Bearer",
        "expiry_date": login.expiry * 1000,
        "scope": _OAUTH_SCOPES,
    }
    if login.id_token:
        creds["id_token"] = login.id_token
    _write_atomic(target_dir / "oauth_creds.json", json.dumps(creds, indent=2) + "\n")

    accounts_doc = {"active": login.email, "old": []}
    _write_atomic(target_dir / "google_accounts.json", json.dumps(accounts_doc, indent=2) + "\n")


# ------------------------------------------------------------------ IDE Plugin (ACP)


def write_acp_credentials(login: IdeLogin, acp_dir: Path | None = None) -> Path:
    """Write `~/.gemini/antigravity-acp/acp_token.json` and ensure `settings.json` uses OAuth."""
    target_dir = acp_dir or (Path.home() / ".gemini" / "antigravity-acp")
    target_dir.mkdir(parents=True, exist_ok=True)
    token_path = target_dir / "acp_token.json"

    existing_project_id = ""
    if token_path.is_file():
        with contextlib.suppress(OSError, ValueError):
            prev = json.loads(token_path.read_text(encoding="utf-8"))
            if isinstance(prev, dict) and isinstance(prev.get("project_id"), str):
                existing_project_id = prev["project_id"].strip()

    client_id, client_secret = _client()
    acp_doc = {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": login.refresh_token,
        "token_uri": TOKEN_URL,
        "scopes": _ACP_SCOPES,
        "project_id": login.project_id.strip() or existing_project_id,
    }
    _write_atomic(token_path, json.dumps(acp_doc))

    settings_path = target_dir / "settings.json"
    settings: dict[str, object] = {}
    if settings_path.is_file():
        with contextlib.suppress(OSError, ValueError):
            parsed = json.loads(settings_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                settings = parsed
    auth = settings.get("auth")
    auth_map = dict(auth) if isinstance(auth, dict) else {}
    auth_map["type"] = "oauth-personal"
    settings["auth"] = auth_map
    _write_atomic(settings_path, json.dumps(settings, indent=2) + "\n")
    return token_path


def read_acp_refresh_token(acp_dir: Path | None = None) -> str:
    """The refresh_token in `acp_token.json`; "" when absent or unreadable."""
    token_path = (acp_dir or (Path.home() / ".gemini" / "antigravity-acp")) / "acp_token.json"
    if not token_path.is_file():
        return ""
    try:
        parsed = json.loads(token_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if isinstance(parsed, dict) and isinstance(parsed.get("refresh_token"), str):
        return parsed["refresh_token"].strip()
    return ""
