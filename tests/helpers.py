"""Shared test doubles: logins shaped like agy's, a file-backed keychain, temp dirs."""

from __future__ import annotations

import base64
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from agylib.accounts import BACKUP_SERVICE, SLOT_ACCOUNT, SLOT_SERVICE

FAKE_AGY = Path(__file__).with_name("fake_agy.py")


def make_login(email: str, refresh: str = "", *, keyring_prefix: bool = False) -> str:
    """A slot value like agy's: plain JSON (Windows) or go-keyring base64 (macOS)."""
    payload = {
        "token": {"access_token": "a", "refresh_token": refresh or f"rt-{email}"},
        "auth_method": "consumer",
        "id_token_email": email,
    }
    text = json.dumps(payload)
    if keyring_prefix:
        return "go-keyring-base64:" + base64.b64encode(text.encode()).decode()
    return text


class FileKeychain:
    """Keychain kept in a JSON file, so a fake agy in another process sees the same slot."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def _load(self) -> dict[str, str]:
        if not self.path.exists():
            return {}
        data: dict[str, str] = json.loads(self.path.read_text(encoding="utf-8"))
        return data

    def _save(self, items: dict[str, str]) -> None:
        self.path.write_text(json.dumps(items), encoding="utf-8")

    def read(self, service: str, account: str) -> str | None:
        return self._load().get(f"{service}|{account}")

    def write(self, service: str, account: str, secret: str) -> None:
        items = self._load()
        items[f"{service}|{account}"] = secret
        self._save(items)

    def delete(self, service: str, account: str) -> None:
        items = self._load()
        items.pop(f"{service}|{account}", None)
        self._save(items)

    def seed(self, emails: list[str], live: str) -> None:
        for email in emails:
            self.write(BACKUP_SERVICE, email, make_login(email))
        self.write(SLOT_SERVICE, SLOT_ACCOUNT, make_login(live))


def temp_dir(test: unittest.TestCase, prefix: str = "agy-test-") -> Path:
    path = Path(tempfile.mkdtemp(prefix=prefix))
    test.addCleanup(shutil.rmtree, path, True)
    return path
