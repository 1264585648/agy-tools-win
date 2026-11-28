"""The credential slot that holds agy's live login, and the account list.

agy reads its credentials from one secret-store item, once, when a process starts.
Switching account therefore means rewriting that item, and every writer takes the
slot lock first: otherwise concurrent tools (quota refresh, manual switch, several
supervisors) would hand a freshly started agy whichever account happened to be in
the slot at that instant.

[INPUT]
- agylib.errors::AccountError (POS: 面向用户的错误)
- agylib.osapi.credstore::Keychain, default_keychain (POS: 凭据存储)
- agylib.osapi.filelock::try_lock, unlock (POS: 跨进程文件锁)
- agylib.paths::ACCOUNTS_FILE, LOCK_FILE, MANUAL_ONLY_FILE (POS: 文件路径常量)
[OUTPUT]
- AccountStore: 读写槽位、读取登录备份、跨进程槽位锁（可让出）
- load_accounts / load_rotation_pool: 读取账号列表与轮换名单
- parse_login / email_of / decode_login: 解析登录凭据（decode_login 给出完整 JSON）
- AccountError: 账号相关失败（自 agylib.errors 转出）
[POS] 凭据槽位与账号仓库。agy 当前登录所在的系统凭据槽位、各账号的登录备份、账号列表与自动轮换名单；
      换号期间持有跨进程槽位锁。
"""

from __future__ import annotations

import base64
import binascii
import json
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from agylib.errors import AccountError
from agylib.osapi.credstore import Keychain, default_keychain
from agylib.osapi.filelock import try_lock, unlock
from agylib.paths import ACCOUNTS_FILE, LOCK_FILE, MANUAL_ONLY_FILE

__all__ = [
    "AccountError",
    "AccountStore",
    "Login",
    "RotationPool",
    "email_of",
    "load_accounts",
    "load_rotation_pool",
    "parse_login",
]

SLOT_SERVICE = "gemini"
SLOT_ACCOUNT = "antigravity"
BACKUP_SERVICE = "gemini-agy-backup"
LOCK_TIMEOUT_SECONDS = 300.0

_KEYRING_PREFIX = "go-keyring-base64:"
_LOCK_POLL_SECONDS = 0.1
_DAMAGED_LOGIN = "保存的登录信息已损坏，请重新添加这个账号"
_NOT_SAVED = "登录信息没有保存成功，请再试一次"


@dataclass(frozen=True)
class Login:
    """The identifying parts of a slot value."""

    email: str  # "unknown" when the token carries none
    auth_method: str  # how the account signed in, e.g. "consumer"; "" when absent
    refresh_token: str  # identifies one sign-in grant; "" when absent


def decode_login(raw: str) -> dict[str, object]:
    """The whole slot value as a JSON object (plain JSON or go-keyring base64)."""
    stripped = raw.strip()
    if stripped.startswith("{") and not stripped.startswith(_KEYRING_PREFIX):
        try:
            payload: object = json.loads(stripped)
        except ValueError as exc:
            raise AccountError(_DAMAGED_LOGIN, f"login is not valid JSON: {exc}") from exc
    else:
        body = stripped.removeprefix(_KEYRING_PREFIX)
        try:
            payload = json.loads(base64.b64decode(body))
        except (binascii.Error, ValueError) as exc:
            raise AccountError(_DAMAGED_LOGIN, f"login is not base64 JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise AccountError(_DAMAGED_LOGIN, "login is not a JSON object")
    return payload


def parse_login(raw: str) -> Login:
    payload = decode_login(raw)
    email = payload.get("id_token_email")
    method = payload.get("auth_method")
    token = payload.get("token")
    refresh = token.get("refresh_token") if isinstance(token, dict) else None
    return Login(
        email if isinstance(email, str) and email else "unknown",
        method if isinstance(method, str) else "",
        refresh if isinstance(refresh, str) else "",
    )


def email_of(raw: str) -> str:
    """Account e-mail inside a slot value ("unknown" when the token carries none)."""
    return parse_login(raw).email


def load_accounts(path: Path = ACCOUNTS_FILE) -> list[str]:
    """E-mails from the accounts file (one per line, blank lines ignored)."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [line.strip() for line in lines if line.strip()]


@dataclass(frozen=True)
class RotationPool:
    accounts: list[str]  # taken in turns as each one runs out of quota
    manual_only: frozenset[str]  # used only when chosen by hand


def load_rotation_pool(
    accounts_file: Path = ACCOUNTS_FILE, manual_only_file: Path = MANUAL_ONLY_FILE
) -> RotationPool:
    """The accounts automatic switching may use, and those it must leave alone."""
    manual_only = frozenset(load_accounts(manual_only_file))
    accounts = [email for email in load_accounts(accounts_file) if email not in manual_only]
    return RotationPool(accounts, manual_only)


class AccountStore:
    """Reads and writes the live slot and the per-account backups.

    Not thread-safe. Writers must hold `locked()`; nesting it is a no-op.
    """

    def __init__(self, keychain: Keychain | None = None, lock_path: Path = LOCK_FILE) -> None:
        self._keychain: Keychain = keychain or default_keychain()
        self._lock_path = lock_path
        self._gate_path = lock_path.with_suffix(".gate")
        self._held = False

    @contextmanager
    def locked(
        self,
        timeout: float = LOCK_TIMEOUT_SECONDS,
        on_wait: Callable[[], None] | None = None,
        *,
        background: bool = False,
    ) -> Iterator[None]:
        """Exclusive cross-process lock; the kernel drops it if the holder dies."""
        if self._held:
            yield
            return
        self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock_path.open("a+b") as handle, self._gate_path.open("a+b") as gate:
            deadline = time.monotonic() + timeout
            if background:
                _wait_for(lambda: _try_background(handle, gate), deadline, on_wait)
            else:
                _acquire_interactive(handle, gate, deadline, on_wait)
            self._held = True
            try:
                yield
            finally:
                self._held = False
                unlock(handle)

    def contended(self) -> bool:
        """Whether an interactive caller is waiting for the lock."""
        self._gate_path.parent.mkdir(parents=True, exist_ok=True)
        with self._gate_path.open("a+b") as gate:
            if not try_lock(gate, exclusive=False):
                return True
            unlock(gate)
            return False

    def slot_raw(self) -> str | None:
        return self._keychain.read(SLOT_SERVICE, SLOT_ACCOUNT)

    def current_email(self) -> str | None:
        raw = self.slot_raw()
        return email_of(raw) if raw else None

    def backup_raw(self, email: str) -> str | None:
        return self._keychain.read(BACKUP_SERVICE, email)

    def write_slot(self, raw: str) -> None:
        if not self._held:
            raise RuntimeError("write_slot requires the slot lock")
        self._keychain.write(SLOT_SERVICE, SLOT_ACCOUNT, raw)
        if self.slot_raw() != raw:
            raise AccountError(_NOT_SAVED, "the slot differs from what was written")

    def clear_slot(self) -> None:
        """Sign agy out, so its next start asks for a fresh login."""
        if not self._held:
            raise RuntimeError("clear_slot requires the slot lock")
        self._keychain.delete(SLOT_SERVICE, SLOT_ACCOUNT)
        if self.slot_raw() is not None:
            raise AccountError(
                "没能清除当前的登录信息，请再试一次", "the slot still holds a login after clearing"
            )

    def write_backup(self, email: str, raw: str) -> None:
        self._keychain.write(BACKUP_SERVICE, email, raw)
        if self.backup_raw(email) != raw:
            raise AccountError(_NOT_SAVED, "the backup differs from what was written")

    def delete_backup(self, email: str) -> None:
        self._keychain.delete(BACKUP_SERVICE, email)

    def activate(self, email: str) -> None:
        """Make `email`'s backup login the live one."""
        raw = self.backup_raw(email)
        if raw is None:
            raise AccountError(
                f"找不到 {email} 保存的登录信息，请在「账号管理」里重新登录这个账号",
                f"no backup login for {email}",
            )
        self.write_slot(raw)


def _try_background(handle: IO[bytes], gate: IO[bytes]) -> bool:
    """Take the lock unless an interactive caller is queued for it."""
    if not try_lock(gate, exclusive=False):
        return False
    try:
        return try_lock(handle, exclusive=True)
    finally:
        unlock(gate)


def _acquire_interactive(
    handle: IO[bytes], gate: IO[bytes], deadline: float, on_wait: Callable[[], None] | None
) -> None:
    # Holding the gate while waiting is what makes background work step aside.
    _wait_for(lambda: try_lock(gate, exclusive=True), deadline, on_wait)
    try:
        _wait_for(lambda: try_lock(handle, exclusive=True), deadline, on_wait)
    finally:
        unlock(gate)


def _wait_for(
    attempt: Callable[[], bool], deadline: float, on_wait: Callable[[], None] | None
) -> None:
    notified = False
    while not attempt():
        if not notified and on_wait is not None:
            notified = True
            on_wait()
        if time.monotonic() >= deadline:
            raise AccountError(
                "另一个操作正在使用账号，等了很久还没有结束，请稍后再试",
                "timed out waiting for the slot lock",
            )
        time.sleep(_LOCK_POLL_SECONDS)
