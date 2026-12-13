"""Talking to Google directly: the HTTP transport and the OAuth access-token refresh.

agy and the Antigravity IDE sign in through the same installed-app OAuth client, so a saved
login's refresh token can be exchanged for an access token without starting either of them.
The client id is agy's public one. Its secret is not kept in this repository: it is read out
of the installed agy binary, which embeds it (several clients' secrets, in fact), and the
one Google accepts is remembered in the state folder. `AGY_OAUTH_CLIENT_ID` /
`AGY_OAUTH_CLIENT_SECRET` override both.

[INPUT]
- agylib.paths::AGY_BIN, STATE_DIR (POS: 文件路径常量)
- agylib.settings::effective_proxy_url (POS: 代理配置)
[OUTPUT]
- Transport / HttpReply: 走本机代理的 HTTPS 请求（POST / GET）
- AccessToken / refresh_access_token: 用刷新令牌换取访问令牌
- oauth_client_id / exchange_authorization_code: 登录用的客户端 id；用授权码换取刷新令牌
- GoogleNetworkError / OAuthRefusedError / AuthCodeRejectedError: 网络失败 / 登录已失效 / 授权码无效
[POS] Google 直连。所有直连 Google 的请求都经由此处（代理、超时、错误归类）。
"""

from __future__ import annotations

import http.client
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from agylib.paths import AGY_BIN, STATE_DIR
from agylib.settings import effective_proxy_url

TOKEN_URL = "https://oauth2.googleapis.com/token"
_DEFAULT_CLIENT_ID = "1071006060591-tmhssin2h21lcre235vtolojh4g403ep.apps.googleusercontent.com"
DEFAULT_TIMEOUT_SECONDS = 15.0
CLIENT_FILE = STATE_DIR / "oauth-client.json"
_SECRET = re.compile(rb"GOCSPX-[A-Za-z0-9_-]{28}")
# Google's answers when the client (not the account) is what it does not accept.
_CLIENT_ERRORS = frozenset({"invalid_client", "unauthorized_client"})


class GoogleNetworkError(Exception):
    """Google could not be reached (or answered with something unreadable)."""


class OAuthRefusedError(Exception):
    """Google refused the refresh token: the login has expired or was revoked."""


class AuthCodeRejectedError(Exception):
    """Google refused the authorization code: mistyped, already redeemed, or expired."""


@dataclass(frozen=True)
class HttpReply:
    status: int
    body: bytes

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def json(self) -> object:
        try:
            return json.loads(self.body)
        except ValueError:
            return None

    def text(self) -> str:
        return self.body.decode("utf-8", "replace")


class Transport:
    """HTTPS requests through the configured proxy (or directly when there is none)."""

    def __init__(
        self,
        proxy_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        retries: int = 2,
    ):
        proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else {}
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler(proxies))
        self._timeout = timeout
        self._retries = max(0, retries)

    @classmethod
    def from_settings(cls) -> Transport:
        return cls(effective_proxy_url())

    def post(self, url: str, body: bytes, headers: dict[str, str]) -> HttpReply:
        return self._send(urllib.request.Request(url, data=body, headers=headers, method="POST"))

    def get(self, url: str, headers: dict[str, str]) -> HttpReply:
        return self._send(urllib.request.Request(url, headers=headers, method="GET"))

    def _send(self, request: urllib.request.Request) -> HttpReply:
        last_exc: Exception | None = None
        for attempt in range(self._retries + 1):
            try:
                with self._opener.open(request, timeout=self._timeout) as response:
                    return HttpReply(response.status, response.read())
            except urllib.error.HTTPError as exc:
                try:
                    return HttpReply(exc.code, exc.read() or b"")
                except (OSError, http.client.HTTPException):
                    return HttpReply(exc.code, b"")
            # URLError, timeouts, TLS EOF, connections cut mid-answer: retry briefly
            except (OSError, ValueError, http.client.HTTPException) as exc:
                last_exc = exc
                if attempt < self._retries:
                    time.sleep(0.4 * (attempt + 1))
                    continue
        raise GoogleNetworkError(str(last_exc)) from last_exc


@dataclass(frozen=True)
class AccessToken:
    token: str
    expires_at: float  # seconds since the epoch
    id_token: str = ""


def _embedded_secrets() -> tuple[str, ...]:
    """Client secrets inside the installed agy binary, in the order they appear."""
    return _secrets_in(AGY_BIN)


@cache
def _secrets_in(binary: Path) -> tuple[str, ...]:
    try:
        data = binary.read_bytes()
    except OSError:
        return ()
    return tuple(dict.fromkeys(match.decode() for match in _SECRET.findall(data)))


def _remembered_secret(client_id: str) -> str:
    try:
        saved = json.loads(CLIENT_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(saved, dict) or saved.get("client_id") != client_id:
        return ""
    secret = saved.get("client_secret")
    return secret if isinstance(secret, str) else ""


def _remember_secret(client_id: str, secret: str) -> None:
    try:
        CLIENT_FILE.parent.mkdir(parents=True, exist_ok=True)
        saved = {"client_id": client_id, "client_secret": secret}
        CLIENT_FILE.write_text(json.dumps(saved), encoding="utf-8")
    except OSError:
        pass  # only a cache: next time the candidates are tried again


def _secret_candidates(client_id: str) -> list[str]:
    """Secrets to try, best first: an override, the one that worked last, then agy's own."""
    override = os.environ.get("AGY_OAUTH_CLIENT_SECRET")
    if override:
        return [override]
    known = _remembered_secret(client_id)
    return list(dict.fromkeys([*([known] if known else []), *_embedded_secrets()]))


def _client() -> tuple[str, str]:
    """The OAuth client id and the secret most likely to be accepted ("" when none is known)."""
    client_id = os.environ.get("AGY_OAUTH_CLIENT_ID") or _DEFAULT_CLIENT_ID
    candidates = _secret_candidates(client_id)
    return client_id, candidates[0] if candidates else ""


def _token_request(
    transport: Transport, client_id: str, secret: str, refresh_token: str
) -> HttpReply:
    form = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
    ).encode()
    return transport.post(TOKEN_URL, form, {"Content-Type": "application/x-www-form-urlencoded"})


def refresh_access_token(transport: Transport, refresh_token: str) -> AccessToken:
    """A fresh access token for the sign-in behind `refresh_token`."""
    if not refresh_token:
        raise OAuthRefusedError("the saved login has no refresh token")
    client_id = os.environ.get("AGY_OAUTH_CLIENT_ID") or _DEFAULT_CLIENT_ID
    candidates = _secret_candidates(client_id)
    if not candidates:
        raise GoogleNetworkError("no OAuth client secret: agy is not installed where expected")
    for secret in candidates:
        reply = _token_request(transport, client_id, secret, refresh_token)
        payload = reply.json()
        refused_client = isinstance(payload, dict) and payload.get("error") in _CLIENT_ERRORS
        if refused_client:
            continue  # this secret belongs to another client (or was rotated): try the next
        overridden = bool(os.environ.get("AGY_OAUTH_CLIENT_SECRET"))
        if reply.ok and not overridden and _remembered_secret(client_id) != secret:
            _remember_secret(client_id, secret)
        break
    if isinstance(payload, dict) and payload.get("error") == "invalid_grant":
        # The grant itself is gone (expired or revoked): a retry will not help. Anything else
        # (invalid_client after a client rotation, say) is not the account's fault.
        raise OAuthRefusedError(str(payload.get("error_description") or payload.get("error")))
    if not reply.ok or not isinstance(payload, dict):
        raise GoogleNetworkError(f"token endpoint answered HTTP {reply.status}")
    token = payload.get("access_token")
    if not isinstance(token, str) or not token:
        raise GoogleNetworkError("token endpoint answered without an access token")
    expires_in = payload.get("expires_in")
    lifetime = float(expires_in) if isinstance(expires_in, int | float) else 3599.0
    id_token = payload.get("id_token")
    return AccessToken(token, time.time() + lifetime, id_token if isinstance(id_token, str) else "")


def oauth_client_id() -> str:
    """The OAuth client agy signs in with (or the `AGY_OAUTH_CLIENT_ID` override)."""
    return os.environ.get("AGY_OAUTH_CLIENT_ID") or _DEFAULT_CLIENT_ID


def exchange_authorization_code(
    transport: Transport, code: str, verifier: str, redirect_uri: str
) -> str:
    """Redeem a sign-in's authorization code (PKCE) for its refresh token."""
    client_id = oauth_client_id()
    candidates = _secret_candidates(client_id)
    if not candidates:
        raise GoogleNetworkError("no OAuth client secret: agy is not installed where expected")
    overridden = bool(os.environ.get("AGY_OAUTH_CLIENT_SECRET"))
    reply: HttpReply | None = None
    payload: object = None
    for secret in candidates:
        form = urllib.parse.urlencode(
            {
                "client_id": client_id,
                "client_secret": secret,
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            }
        ).encode()
        reply = transport.post(
            TOKEN_URL, form, {"Content-Type": "application/x-www-form-urlencoded"}
        )
        payload = reply.json()
        if isinstance(payload, dict) and payload.get("error") in _CLIENT_ERRORS:
            continue  # this secret belongs to another client: try the next
        if reply.ok and not overridden and _remembered_secret(client_id) != secret:
            _remember_secret(client_id, secret)
        break
    if isinstance(payload, dict) and payload.get("error") == "invalid_grant":
        raise AuthCodeRejectedError(str(payload.get("error_description") or "invalid_grant"))
    if reply is None or not reply.ok or not isinstance(payload, dict):
        status = reply.status if reply is not None else 0
        raise GoogleNetworkError(f"token endpoint answered HTTP {status}")
    refresh_token = payload.get("refresh_token")
    if not isinstance(refresh_token, str) or not refresh_token:
        raise GoogleNetworkError("token endpoint answered without a refresh token")
    return refresh_token
