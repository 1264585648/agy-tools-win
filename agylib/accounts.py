"""The keychain slot that holds agy's live login, and the account list.

agy reads its credentials from one keychain item, once, when a process starts.
Switching account therefore means rewriting that item, and every writer takes the
slot lock first: otherwise concurrent tools (quota refresh, manual switch, several
supervisors) would hand a freshly started agy whichever account happened to be in
the slot at that instant.

[INPUT]
- agylib.errors::UserFacingError (POS: 面向用户的错误)
- agylib.paths::ACCOUNTS_FILE, LOCK_FILE, MANUAL_ONLY_FILE (POS: 文件路径常量)
[OUTPUT]
- AccountStore: 读写槽位、读取登录备份、跨进程槽位锁（可让出）
- MacKeychain: macOS 钥匙串访问
- load_accounts / load_rotation_pool: 读取账号列表与轮换名单
- parse_login / email_of: 解析登录凭据
[POS] 钥匙串槽位与账号仓库。agy 当前登录所在的钥匙串槽位、各账号的登录备份、账号列表与自动轮换名单；
      换号期间持有跨进程槽位锁。
"""

from __future__ import annotations

import base64
import binascii
import fcntl
import json
import re
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Protocol

from agylib.errors import UserFacingError
from agylib.paths import ACCOUNTS_FILE, LOCK_FILE, MANUAL_ONLY_FILE

SLOT_SERVICE = "gemini"
SLOT_ACCOUNT = "antigravity"
BACKUP_SERVICE = "gemini-agy-backup"
LOCK_TIMEOUT_SECONDS = 300.0

_KEYRING_PREFIX = "go-keyring-base64:"
_LOCK_POLL_SECONDS = 0.1
_SECURITY_ITEM_NOT_FOUND = 44  # `security` exit status for a missing item
_DAMAGED_LOGIN = "保存的登录信息已损坏，请重新添加这个账号"
_NOT_SAVED = "登录信息没有保存成功，请再试一次"
# Names and secrets are embedded in a single-quoted `security -i` command line.
_SAFE_TEXT = re.compile(r"[A-Za-z0-9@+/=:._-]+")


class AccountError(UserFacingError):
    """A keychain or slot operation failed."""


class Keychain(Protocol):
    def read(self, service: str, account: str) -> str | None: ...

    def write(self, service: str, account: str, secret: str) -> None: ...

    def delete(self, service: str, account: str) -> None:
        """Remove the item; already absent is fine."""
        ...


class MacKeychain:
    """macOS `security` backend.

    Writes go through `security -i` (command on stdin) so the secret never shows up
    in the process list. Its line buffer holds ~4 KB while real secrets are <1 KB,
    and `AccountStore.write_slot` reads every write back, so an overflow fails loudly.
    `keychain_path` targets a specific keychain file instead of the default search list.
    """

    def __init__(self, keychain_path: Path | None = None) -> None:
        self._target = str(keychain_path) if keychain_path else None

    def read(self, service: str, account: str) -> str | None:
        cmd = ["security", "find-generic-password", "-s", service, "-a", account, "-w"]
        if self._target:
            cmd.append(self._target)
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        return proc.stdout.strip() if proc.returncode == 0 else None

    def write(self, service: str, account: str, secret: str) -> None:
        target = self._target or ""
        if not all(
            _SAFE_TEXT.fullmatch(text) for text in (service, account, secret, target or "-")
        ):
            raise AccountError(
                "登录信息里有无法保存的字符，请重新添加这个账号",
                "refused a keychain write: text outside the safe set",
            )
        command = f"add-generic-password -s {service} -a {account} -w '{secret}' -U {target}\n"
        proc = subprocess.run(
            ["security", "-i"], input=command, capture_output=True, text=True, check=False
        )
        if proc.returncode != 0:
            raise AccountError(
                "没能保存登录信息，请确认钥匙串已解锁后再试",
                f"keychain write failed: {proc.stderr.replace(secret, '***').strip()}",
            )

    def delete(self, service: str, account: str) -> None:
        cmd = ["security", "delete-generic-password", "-s", service, "-a", account]
        if self._target:
            cmd.append(self._target)
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode not in (0, _SECURITY_ITEM_NOT_FOUND):
            raise AccountError(
                "没能清除登录信息，请确认钥匙串已解锁后再试",
                f"keychain delete failed: {proc.stderr.strip()}",
            )


@dataclass(frozen=True)
class Login:
    """The identifying parts of a slot value."""

    email: str  # "unknown" when the token carries none
    auth_method: str  # how the account signed in, e.g. "consumer"; "" when absent
    refresh_token: str  # identifies one sign-in grant; "" when absent


def parse_login(raw: str) -> Login:
    body = raw.strip().removeprefix(_KEYRING_PREFIX)
    try:
        payload: object = json.loads(base64.b64decode(body))
    except (binascii.Error, ValueError) as exc:
        raise AccountError(_DAMAGED_LOGIN, f"login is not base64 JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise AccountError(_DAMAGED_LOGIN, "login is not a JSON object")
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
        self._keychain: Keychain = keychain or MacKeychain()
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
        """Exclusive cross-process lock; the kernel drops it if the holder dies.

        Interactive callers (starting or switching a session) queue on a gate while they
        wait. Background callers (quota refresh) neither take the lock while the gate is
        occupied nor keep it: a running one polls `contended()` and lets go.
        """
        if self._held:
            yield
            return
        self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock_path.open("a") as handle, self._gate_path.open("a") as gate:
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
                fcntl.flock(handle, fcntl.LOCK_UN)

    def contended(self) -> bool:
        """Whether an interactive caller is waiting for the lock."""
        self._gate_path.parent.mkdir(parents=True, exist_ok=True)
        with self._gate_path.open("a") as gate:
            if not _try_lock(gate, fcntl.LOCK_SH):
                return True
            fcntl.flock(gate, fcntl.LOCK_UN)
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


def _try_lock(handle: IO[str], mode: int) -> bool:
    try:
        fcntl.flock(handle, mode | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def _try_background(handle: IO[str], gate: IO[str]) -> bool:
    """Take the lock unless an interactive caller is queued for it."""
    if not _try_lock(gate, fcntl.LOCK_SH):
        return False
    try:
        return _try_lock(handle, fcntl.LOCK_EX)
    finally:
        fcntl.flock(gate, fcntl.LOCK_UN)


def _acquire_interactive(
    handle: IO[str], gate: IO[str], deadline: float, on_wait: Callable[[], None] | None
) -> None:
    # Holding the gate while waiting is what makes background work step aside.
    _wait_for(lambda: _try_lock(gate, fcntl.LOCK_EX), deadline, on_wait)
    try:
        _wait_for(lambda: _try_lock(handle, fcntl.LOCK_EX), deadline, on_wait)
    finally:
        fcntl.flock(gate, fcntl.LOCK_UN)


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
