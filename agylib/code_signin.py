"""Adding an account by signing in with Google, without agy's 60-second window.

agy's own sign-in (`add_account.AccountAdder`) only waits 60 s for the code, which is too
short for picking a browser, signing in and copying the code back. Here the core makes the
same sign-in link itself (agy's public OAuth client, its scopes and its callback page, with
a fresh PKCE pair), waits for the code as long as the user needs, redeems it for a refresh
token, and saves the account through the refresh-token import (`tokens.import_tokens`).
The active login slot is never touched, so nothing has to be locked or handed back.

A rejected code (already used, mistyped, or a network failure) does not end the attempt:
the same link can be opened again for a new code, so the app is told and keeps waiting.

[INPUT]
- agylib.accounts::AccountError, AccountStore, parse_login (POS: 凭据槽位与账号仓库)
- agylib.add_account::AddAccountCancelledError, AddAccountError, Added (POS: 添加账号流程)
- agylib.add_account_io::CommandReader, Event (POS: 添加账号的输入输出)
- agylib.google_api (POS: Google 直连)
- agylib.paths::ACCOUNTS_FILE (POS: 文件路径常量)
- agylib.tokens::ImportOutcome, import_tokens (POS: 刷新令牌导入)
[OUTPUT]
- SignInLink / new_link: 生成带 PKCE 的 Google 登录链接
- code_from: 从粘贴内容（授权码或回调地址）取出授权码
- CodeSignIn: 不限时地等待授权码，换成刷新令牌后保存账号
[POS] 不限时的浏览器登录添加账号。软件自己生成登录链接并兑换授权码，不再启动 agy。
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import queue
import re
import secrets
import urllib.parse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from agylib import google_api
from agylib.accounts import AccountError, AccountStore, parse_login
from agylib.add_account import AddAccountCancelledError, AddAccountError, Added
from agylib.add_account_io import CommandReader, Event
from agylib.paths import ACCOUNTS_FILE
from agylib.tokens import ImportOutcome, import_tokens

AUTH_URL = "https://accounts.google.com/o/oauth2/auth"
# agy's own callback page: it shows the authorization code for the user to copy.
REDIRECT_URI = "https://antigravity.google/oauth-callback"
# The scopes agy asks for, so the saved login works everywhere an agy login does.
SCOPES = (
    "https://www.googleapis.com/auth/cloud-platform",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/cclog",
    "https://www.googleapis.com/auth/experimentsandconfigs",
    "https://www.googleapis.com/auth/aicode",
    "openid",
)

_CODE_IN_TEXT = re.compile(r"[?&#]code=([^&#\s]+)")

Emit = Callable[[Mapping[str, object]], None]
ImportTokens = Callable[[Sequence[str], AccountStore, Path], list[ImportOutcome]]


@dataclass(frozen=True)
class SignInLink:
    url: str
    verifier: str  # PKCE code verifier: proves the code is redeemed by whoever made the link
    state: str


def new_link(client_id: str) -> SignInLink:
    verifier = secrets.token_urlsafe(64)  # 86 characters, inside PKCE's 43..128
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    state = secrets.token_urlsafe(16)
    query = urllib.parse.urlencode(
        {
            "access_type": "offline",
            "client_id": client_id,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "prompt": "consent",
            "redirect_uri": REDIRECT_URI,
            "response_type": "code",
            "scope": " ".join(SCOPES),
            "state": state,
        },
        quote_via=urllib.parse.quote,
    )
    return SignInLink(f"{AUTH_URL}?{query}", verifier, state)


def code_from(pasted: str) -> str:
    """The authorization code in what the user pasted: the code itself, or the callback URL."""
    text = pasted.strip()
    found = _CODE_IN_TEXT.search(text)
    return urllib.parse.unquote(found.group(1)) if found else text


class _RejectedError(Exception):
    """This code did not work; the attempt goes on and another code can be pasted."""


class CodeSignIn:
    """One sign-in attempt. Same protocol as `AccountAdder`: progress goes to `emit` as
    events ("url", then "rejected" for each code that did not work), and `command_fd`
    carries the app's commands, one JSON object per line: {"cmd": "code", "value": "..."}
    or {"cmd": "cancel"}. There is no time limit: the attempt waits until one of them.
    """

    def __init__(
        self,
        store: AccountStore,
        emit: Emit,
        command_fd: int,
        *,
        accounts_file: Path = ACCOUNTS_FILE,
        transport_factory: Callable[[], google_api.Transport] = (
            google_api.Transport.from_settings
        ),
        save_tokens: ImportTokens = import_tokens,
    ) -> None:
        self._store = store
        self._emit = emit
        self._command_fd = command_fd
        self._accounts_file = accounts_file
        self._transport_factory = transport_factory
        self._save_tokens = save_tokens

    def run(self) -> Added:
        link = new_link(google_api.oauth_client_id())
        # expires_in 0: the link does not run out, so the app shows no countdown.
        self._emit({"event": "url", "url": link.url, "expires_in": 0})
        events: queue.Queue[Event] = queue.Queue()
        CommandReader(self._command_fd, events).start()
        while True:
            kind, payload = events.get()
            if kind != "command" or not isinstance(payload, Mapping):
                continue
            command, value = payload.get("cmd"), payload.get("value")
            if command == "cancel":
                raise AddAccountCancelledError("已取消")
            if command == "code" and isinstance(value, str) and value.strip():
                try:
                    return self._redeem(code_from(value), link)
                except _RejectedError as exc:
                    self._emit({"event": "rejected", "message": str(exc)})

    def _redeem(self, code: str, link: SignInLink) -> Added:
        transport = self._transport_factory()
        try:
            refresh_token = google_api.exchange_authorization_code(
                transport, code, link.verifier, REDIRECT_URI
            )
        except google_api.AuthCodeRejectedError as exc:
            raise _RejectedError(
                "授权码无效或已经用过：请在浏览器里重新打开同一个登录链接，拿到新的授权码再粘贴"
            ) from exc
        except google_api.GoogleNetworkError as exc:
            raise _RejectedError(
                "连不上 Google，请检查网络或代理；然后重新打开登录链接拿一个新的授权码再试"
            ) from exc
        outcomes = self._save_tokens([refresh_token], self._store, self._accounts_file)
        outcome = outcomes[0]
        if outcome.error:
            raise AddAccountError(f"登录成功了，但保存账号失败：{outcome.error}")
        return Added(outcome.email, outcome.is_new, self._auth_method(outcome.email))

    def _auth_method(self, email: str) -> str:
        raw = self._store.backup_raw(email)
        with contextlib.suppress(AccountError):
            return parse_login(raw).auth_method if raw else ""
        return ""
