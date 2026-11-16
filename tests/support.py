"""Shared test doubles."""

from __future__ import annotations

import base64
import json
from pathlib import Path

from agylib.accounts import BACKUP_SERVICE, SLOT_ACCOUNT, SLOT_SERVICE

FIXTURES = Path(__file__).parent / "fixtures"


def make_token(email: str, access: str = "access") -> str:
    """A slot value shaped like the one agy stores."""
    payload = {
        "token": {"access_token": access, "refresh_token": "refresh"},
        "auth_method": "oauth",
        "id_token_email": email,
    }
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    return "go-keyring-base64:" + encoded


class FakeKeychain:
    """In-memory keychain; `corrupt_writes` simulates a lossy backend."""

    def __init__(self, corrupt_writes: bool = False) -> None:
        self.items: dict[tuple[str, str], str] = {}
        self.writes: list[tuple[str, str, str]] = []
        self._corrupt = corrupt_writes

    def read(self, service: str, account: str) -> str | None:
        return self.items.get((service, account))

    def write(self, service: str, account: str, secret: str) -> None:
        self.writes.append((service, account, secret))
        self.items[(service, account)] = secret[:-1] if self._corrupt else secret

    def seed(self, emails: list[str], live: str) -> None:
        """Backups for every account; `live` is the account currently in the slot."""
        for email in emails:
            self.items[(BACKUP_SERVICE, email)] = make_token(email, access="backup")
        self.items[(SLOT_SERVICE, SLOT_ACCOUNT)] = make_token(live, access="live")
