"""Adding an account: agy runs its own Google sign-in against an emptied credential slot.

While agy waits for the browser it also polls the slot, so the slot stays empty, and locked,
for the whole attempt (agy itself gives up after 60 s). A login that shows up is told apart
from one a running session wrote back by its refresh token: a fresh sign-in always gets a
new one, a written-back login carries one that is already known.

[INPUT]
- agylib.accounts::AccountError, AccountStore, load_accounts, LOCK_TIMEOUT_SECONDS, parse_login
  (POS: 凭据槽位与账号仓库)
- agylib.add_account_io::AgyConsole, CommandReader, Event, spawn_console (POS: 添加账号的输入输出)
- agylib.errors::UserFacingError (POS: 面向用户的错误)
- agylib.osapi.browser (POS: 浏览器登录拦截桩)
- agylib.paths::ACCOUNTS_FILE, AGY_BIN, QUOTA_GEMINI_DIR, SLOT_OWNER_FILE (POS: 文件路径常量)
- agylib.probe::install_open_stub, prepare_quota_dir (POS: agy 探测运行)
- agylib.roster (POS: 账号名单编辑)
- agylib.settings::apply_proxy_env (POS: 代理环境注入)
- agylib.termination::exit_on_termination (POS: 终止信号处理)
[OUTPUT]
- AccountAdder: 驱动一次登录并回报登录链接与结果
- recover_slot: 登录中途被打断时把槽位还给原账号
[POS] 添加账号流程。借 agy 自带的 Google 登录往清空的槽位里登录，取得新账号后写入备份与账号列表。
"""

from __future__ import annotations

import contextlib
import os
import queue
import re
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from agylib import roster
from agylib.accounts import (
    LOCK_TIMEOUT_SECONDS,
    AccountError,
    AccountStore,
    load_accounts,
    parse_login,
)
from agylib.add_account_io import AgyConsole, CommandReader, Event, spawn_console
from agylib.errors import UserFacingError
from agylib.osapi import browser, procs
from agylib.paths import ACCOUNTS_FILE, AGY_BIN, QUOTA_GEMINI_DIR, SLOT_OWNER_FILE
from agylib.probe import install_open_stub, prepare_quota_dir
from agylib.settings import apply_proxy_env
from agylib.termination import exit_on_termination

# agy gives up on its own after 60 s ("timeout 60s" under the link); the margin covers its start-up.
ATTEMPT_SECONDS = 75.0
SIGN_IN_SECONDS = 60

_POLL_SECONDS = 0.3
# The newline after the URL is what proves it has arrived whole.
_URL = re.compile(r"https://accounts\.google\.com/\S+(?=\s)")
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")

Emit = Callable[[Mapping[str, object]], None]
Command = Mapping[str, object]


class AddAccountError(UserFacingError):
    """The attempt ended without a new account."""


class AddAccountCancelledError(AddAccountError):
    """The user (or the app that was showing the attempt) walked away."""


@dataclass(frozen=True)
class Added:
    email: str
    is_new: bool  # False when the account was already listed: its login was renewed
    auth_method: str


def _grant_of(raw: str | None) -> str:
    if raw is None:
        return ""
    try:
        return parse_login(raw).refresh_token
    except AccountError:
        return ""


def _plain(match: re.Match[str]) -> str:
    # A pseudo console (Windows) moves to the next line with cursor positioning and skips
    # blanks with cursor-forward instead of printing them: keep those as whitespace, or the
    # URL runs straight into the next line's text.
    final = match.group(0)[-1]
    if final in "Hf":
        return "\n"
    return " " if final == "C" else ""


def sign_in_url(printed: str, intercepted: str | None) -> str:
    """The sign-in link: as agy printed it, else as the browser stand-in caught it."""
    found = _URL.search(_ANSI.sub(_plain, printed))
    return found.group(0) if found else (intercepted or "")


def _ended_without_login(printed: str) -> AddAccountError:
    """Why agy gave up, in words the user can act on; agy's own error line goes to the journal."""
    plain = _ANSI.sub("", printed)
    errors = [ln.strip() for ln in plain.splitlines() if ln.strip().lower().startswith("error")]
    detail = errors[0] if errors else ""
    if "invalid_grant" in plain:
        return AddAccountError("授权码无效或已过期，请重新添加并尽快粘贴新的授权码", detail)
    return AddAccountError("授权没有完成，请重新添加", detail)


class AccountAdder:
    """One sign-in attempt. `emit` reports progress as events; `command_fd` carries the app's
    commands, one JSON object per line: {"cmd": "code", "value": "..."} pastes the
    authorization code into agy, {"cmd": "cancel"} stops the attempt.
    """

    def __init__(
        self,
        store: AccountStore,
        emit: Emit,
        command_fd: int,
        *,
        agy_bin: Path = AGY_BIN,
        gemini_dir: Path = QUOTA_GEMINI_DIR,
        accounts_file: Path = ACCOUNTS_FILE,
        owner_file: Path = SLOT_OWNER_FILE,
        attempt_seconds: float = ATTEMPT_SECONDS,
        lock_timeout: float = LOCK_TIMEOUT_SECONDS,
    ) -> None:
        self._store = store
        self._emit = emit
        self._command_fd = command_fd
        self._agy_bin = agy_bin
        self._gemini_dir = gemini_dir
        self._accounts_file = accounts_file
        self._owner_file = owner_file
        self._attempt_seconds = attempt_seconds
        self._lock_timeout = lock_timeout
        self._url_sent = False

    def run(self) -> Added:
        with (
            exit_on_termination(),
            self._store.locked(
                self._lock_timeout, on_wait=lambda: self._emit({"event": "waiting"})
            ),
        ):
            original = self._store.slot_raw()
            known = {_grant_of(original)} | {
                _grant_of(self._store.backup_raw(email))
                for email in load_accounts(self._accounts_file)
            }
            self._remember_owner(original)
            try:
                self._store.clear_slot()
                return self._sign_in(known - {""})
            finally:
                self._hand_back(original)

    def _remember_owner(self, original: str | None) -> None:
        """Name the login to restore should this process die with the slot empty."""
        if original is None:
            return
        with contextlib.suppress(AccountError, OSError):
            email = parse_login(original).email
            self._owner_file.parent.mkdir(parents=True, exist_ok=True)
            self._owner_file.write_text(email, encoding="utf-8")

    def _hand_back(self, original: str | None) -> None:
        # Without a previous login the new one simply stays: agy has nothing else to use.
        if original is not None and self._store.slot_raw() != original:
            self._store.write_slot(original)
        self._owner_file.unlink(missing_ok=True)

    def _sign_in(self, known: set[str]) -> Added:
        prepare_quota_dir()
        with tempfile.TemporaryDirectory(prefix="agy-add-", ignore_cleanup_errors=True) as tmp:
            marker = Path(tmp) / "browser-requested"
            env = browser.stub_env(
                apply_proxy_env({**os.environ, "TERM": "xterm-256color"}),
                install_open_stub(),
                marker,
            )
            argv = procs.command_for(
                self._agy_bin, ["--gemini_dir", str(self._gemini_dir), "-p", "/usage"]
            )
            events: queue.Queue[Event] = queue.Queue()
            CommandReader(self._command_fd, events).start()
            with spawn_console(argv, env, events) as console:
                return self._await_login(console, events, marker, known)

    def _await_login(
        self, console: AgyConsole, events: queue.Queue[Event], marker: Path, known: set[str]
    ) -> Added:
        deadline = time.monotonic() + self._attempt_seconds
        printed = ""
        agy_open = True
        while time.monotonic() < deadline:
            with contextlib.suppress(queue.Empty):
                kind, payload = events.get(timeout=_POLL_SECONDS)
                if kind == "output" and isinstance(payload, bytes):
                    printed += payload.decode(errors="replace")
                elif kind == "closed":
                    agy_open = False
                elif kind == "command" and isinstance(payload, Mapping):
                    self._apply(payload, console)
            self._announce_url(sign_in_url(printed, browser.read_marker(marker)), deadline)
            if (raw := self._store.slot_raw()) is not None:
                return self._accept(raw, known)
            if not agy_open:
                raise _ended_without_login(printed)
        raise AddAccountError("授权超时，请重新添加")

    def _announce_url(self, url: str, deadline: float) -> None:
        if self._url_sent or not url:
            return
        self._url_sent = True
        expires_in = min(SIGN_IN_SECONDS, max(0, round(deadline - time.monotonic())))
        self._emit({"event": "url", "url": url, "expires_in": expires_in})

    @staticmethod
    def _apply(command: Command, console: AgyConsole) -> None:
        kind, value = command.get("cmd"), command.get("value")
        if kind == "cancel":
            raise AddAccountCancelledError("已取消")
        if kind == "code" and isinstance(value, str) and value.strip():
            console.write(value.strip().encode() + b"\r")

    def _accept(self, raw: str, known: set[str]) -> Added:
        try:
            login = parse_login(raw)
        except AccountError as exc:
            raise AddAccountError("无法识别登录信息，请重新添加", exc.for_journal()) from exc
        if login.email == "unknown":
            raise AddAccountError("无法识别账号邮箱，请重新添加")
        if login.refresh_token in known:
            raise AddAccountError("添加过程被正在运行的会话打断，请再试一次")
        self._store.write_backup(login.email, raw)
        is_new = roster.add_account(login.email, self._accounts_file)
        return Added(login.email, is_new, login.auth_method)


def recover_slot(store: AccountStore, owner_file: Path = SLOT_OWNER_FILE) -> bool:
    """Put the previous login back when a sign-in attempt died with the slot empty.

    True when a login was restored. An attempt still running holds the lock, so this waits
    for it and then finds nothing to do.
    """
    if not owner_file.exists():
        return False
    with store.locked():
        try:
            email = owner_file.read_text(encoding="utf-8").strip()
        except OSError:
            return False
        restored = bool(email) and store.slot_raw() is None
        if restored:
            store.activate(email)
        owner_file.unlink(missing_ok=True)
        return restored
