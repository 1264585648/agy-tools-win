"""The keychain slot that holds agy's live login, and the account list.

agy reads its credentials from one keychain item, once, when a process starts.
Switching account therefore means rewriting that item, and every writer takes the
slot lock first: otherwise concurrent tools (quota refresh, manual switch, several
supervisors) would hand a freshly started agy whichever account happened to be in
the slot at that instant.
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

from agylib.paths import ACCOUNTS_FILE, LOCK_FILE, MANUAL_ONLY_FILE

SLOT_SERVICE = "gemini"
SLOT_ACCOUNT = "antigravity"
BACKUP_SERVICE = "gemini-agy-backup"
LOCK_TIMEOUT_SECONDS = 300.0

_KEYRING_PREFIX = "go-keyring-base64:"
_LOCK_POLL_SECONDS = 0.1
# Names and secrets are embedded in a single-quoted `security -i` command line.
_SAFE_TEXT = re.compile(r"[A-Za-z0-9@+/=:._-]+")


class AccountError(RuntimeError):
    """A keychain or slot operation failed."""


class Keychain(Protocol):
    def read(self, service: str, account: str) -> str | None: ...

    def write(self, service: str, account: str, secret: str) -> None: ...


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
            raise AccountError("拒绝写入钥匙串: 内容含不安全字符")
        command = f"add-generic-password -s {service} -a {account} -w '{secret}' -U {target}\n"
        proc = subprocess.run(
            ["security", "-i"], input=command, capture_output=True, text=True, check=False
        )
        if proc.returncode != 0:
            detail = proc.stderr.replace(secret, "***").strip()
            raise AccountError(f"写入钥匙串失败: {detail}")


def email_of(raw: str) -> str:
    """Account e-mail inside a slot value ("unknown" when the token carries none)."""
    body = raw.strip()
    body = body.removeprefix(_KEYRING_PREFIX)
    try:
        payload: object = json.loads(base64.b64decode(body))
    except (binascii.Error, ValueError) as exc:
        raise AccountError("钥匙串中的登录信息无法解析") from exc
    if not isinstance(payload, dict):
        raise AccountError("钥匙串中的登录信息格式不正确")
    email = payload.get("id_token_email")
    return email if isinstance(email, str) and email else "unknown"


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
        self._held = False

    @contextmanager
    def locked(
        self, timeout: float = LOCK_TIMEOUT_SECONDS, on_wait: Callable[[], None] | None = None
    ) -> Iterator[None]:
        """Exclusive cross-process lock; the kernel drops it if the holder dies."""
        if self._held:
            yield
            return
        self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock_path.open("a") as handle:
            _acquire(handle, timeout, on_wait)
            self._held = True
            try:
                yield
            finally:
                self._held = False
                fcntl.flock(handle, fcntl.LOCK_UN)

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
            raise AccountError("槽位写入后校验不一致")

    def activate(self, email: str) -> None:
        """Make `email`'s backup login the live one."""
        raw = self.backup_raw(email)
        if raw is None:
            raise AccountError(f"找不到 {email} 的备份登录，请先 OAuth 登录一次")
        self.write_slot(raw)


def _acquire(handle: IO[str], timeout: float, on_wait: Callable[[], None] | None) -> None:
    deadline = time.monotonic() + timeout
    notified = False
    while True:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if not notified and on_wait is not None:
                notified = True
                on_wait()
            if time.monotonic() >= deadline:
                raise AccountError("另一个 agy 工具正在切换账号，等待超时") from None
            time.sleep(_LOCK_POLL_SECONDS)
