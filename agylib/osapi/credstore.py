"""Secret storage holding agy's live login and the per-account backups.

agy itself reads its login from the OS secret store through go-keyring: the macOS keychain
item (service "gemini", account "antigravity"), or on Windows the generic credential
"gemini:antigravity". Backups use the same store under another service name.

[INPUT]
- agylib.errors::AccountError (POS: 面向用户的错误)
- agylib.osapi::IS_WINDOWS (POS: 系统适配层)
[OUTPUT]
- Keychain: 读写删接口
- MacKeychain / WinCredKeychain / MemoryKeychain: 三种实现
- default_keychain: 按系统取实现
- CredentialError: 凭据存储失败
[POS] 凭据存储。agy 登录槽位与各账号登录备份的读写。
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Protocol

from agylib.errors import AccountError
from agylib.osapi import IS_WINDOWS

_SECURITY_ITEM_NOT_FOUND = 44  # `security` exit status for a missing item
# Names and secrets are embedded in a single-quoted `security -i` command line.
_SAFE_TEXT = re.compile(r"[A-Za-z0-9@+/=:._-]+")


class CredentialError(AccountError):
    """The OS secret store refused an operation."""


class Keychain(Protocol):
    def read(self, service: str, account: str) -> str | None: ...

    def write(self, service: str, account: str, secret: str) -> None: ...

    def delete(self, service: str, account: str) -> None:
        """Remove the item; already absent is fine."""
        ...


class MemoryKeychain:
    """In-process store: tests and dry runs."""

    def __init__(self, items: dict[tuple[str, str], str] | None = None) -> None:
        self.items: dict[tuple[str, str], str] = dict(items or {})

    def read(self, service: str, account: str) -> str | None:
        return self.items.get((service, account))

    def write(self, service: str, account: str, secret: str) -> None:
        self.items[(service, account)] = secret

    def delete(self, service: str, account: str) -> None:
        self.items.pop((service, account), None)


class WinCredKeychain:
    """Windows Credential Manager, laid out the way go-keyring's wincred backend expects."""

    @staticmethod
    def target(service: str, account: str) -> str:
        return f"{service}:{account}"

    def read(self, service: str, account: str) -> str | None:
        from agylib.osapi import _win32

        try:
            blob = _win32.cred_read(self.target(service, account))
        except OSError as exc:
            raise CredentialError("读取 Windows 凭据管理器失败", str(exc)) from exc
        return None if blob is None else blob.decode("utf-8", errors="replace").strip()

    def write(self, service: str, account: str, secret: str) -> None:
        from agylib.osapi import _win32

        if not (service and account and secret):
            raise CredentialError(
                "登录信息不完整，请重新添加这个账号", "refused an empty credential write"
            )
        try:
            _win32.cred_write(self.target(service, account), account, secret.encode("utf-8"))
        except OSError as exc:
            raise CredentialError("没能保存登录信息到 Windows 凭据管理器", str(exc)) from exc

    def delete(self, service: str, account: str) -> None:
        from agylib.osapi import _win32

        try:
            _win32.cred_delete(self.target(service, account))
        except OSError as exc:
            raise CredentialError("没能清除 Windows 凭据管理器中的登录信息", str(exc)) from exc


class MacKeychain:
    """macOS `security` backend."""

    def __init__(self, keychain_path: Path | None = None) -> None:
        self._target = str(keychain_path) if keychain_path else None

    def _with_target(self, cmd: list[str]) -> list[str]:
        return [*cmd, self._target] if self._target else cmd

    def read(self, service: str, account: str) -> str | None:
        cmd = ["security", "find-generic-password", "-s", service, "-a", account, "-w"]
        proc = subprocess.run(self._with_target(cmd), capture_output=True, text=True, check=False)
        return proc.stdout.strip() if proc.returncode == 0 else None

    def write(self, service: str, account: str, secret: str) -> None:
        target = self._target or ""
        if not all(_SAFE_TEXT.fullmatch(t) for t in (service, account, secret, target or "-")):
            raise CredentialError(
                "登录信息里有无法保存的字符，请重新添加这个账号",
                "refused a keychain write: text outside the safe set",
            )
        command = f"add-generic-password -s {service} -a {account} -w '{secret}' -U {target}\n"
        proc = subprocess.run(
            ["security", "-i"], input=command, capture_output=True, text=True, check=False
        )
        if proc.returncode != 0:
            raise CredentialError(
                "没能保存登录信息，请确认钥匙串已解锁后再试",
                f"keychain write failed: {proc.stderr.replace(secret, '***').strip()}",
            )

    def delete(self, service: str, account: str) -> None:
        cmd = ["security", "delete-generic-password", "-s", service, "-a", account]
        proc = subprocess.run(self._with_target(cmd), capture_output=True, text=True, check=False)
        if proc.returncode not in (0, _SECURITY_ITEM_NOT_FOUND):
            raise CredentialError(
                "没能清除登录信息，请确认钥匙串已解锁后再试",
                f"keychain delete failed: {proc.stderr.strip()}",
            )


def default_keychain() -> Keychain:
    return WinCredKeychain() if IS_WINDOWS else MacKeychain()
