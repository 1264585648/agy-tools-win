"""Account discovery: locating data folders, converting logins, merging and importing."""

from __future__ import annotations

import json
import time
import unittest
from pathlib import Path

from agylib import discovery
from agylib.accounts import (
    BACKUP_SERVICE,
    SLOT_ACCOUNT,
    SLOT_SERVICE,
    AccountStore,
    load_accounts,
    parse_login,
)
from agylib.osapi.credstore import MemoryKeychain
from tests.helpers import make_login, temp_dir


def tools_record(email: str, *, expiry: int = 2_000_000_000, **flags: object) -> dict[str, object]:
    return {
        "id": email,
        "email": email,
        "token": {
            "access_token": "at",
            "refresh_token": f"rt-{email}",
            "expires_in": 3599,
            "expiry_timestamp": expiry,
            "oauth_client_key": "antigravity_enterprise",
        },
        "quota": {"subscription_tier": "PRO", "is_forbidden": False},
        **flags,
    }


def write_tools_dir(root: Path, records: list[dict[str, object]]) -> Path:
    (root / "accounts").mkdir(parents=True)
    (root / "accounts.json").write_text(json.dumps({"accounts": []}), encoding="utf-8")
    for record in records:
        path = root / "accounts" / f"{record['id']}.json"
        path.write_text(json.dumps(record), encoding="utf-8")
    return root


class ExpiryTest(unittest.TestCase):
    def test_reads_agys_seven_digit_fractions_and_offsets(self) -> None:
        stamp = discovery.parse_expiry("2026-11-26T14:48:22.4949327+08:00")
        self.assertAlmostEqual(stamp, 1795675702.494932, places=3)

    def test_unknown_text_is_zero(self) -> None:
        self.assertEqual(discovery.parse_expiry("soon"), 0.0)
        self.assertEqual(discovery.parse_expiry(None), 0.0)


class ToolsConversionTest(unittest.TestCase):
    def test_becomes_a_slot_value_agy_and_the_store_understand(self) -> None:
        raw = discovery.slot_value_from_tools(tools_record("a@x.com"), writer_id="w1")
        assert raw is not None
        login = parse_login(raw)
        self.assertEqual((login.email, login.refresh_token), ("a@x.com", "rt-a@x.com"))
        value = json.loads(raw)
        self.assertEqual(value["writer_id"], "w1")
        self.assertEqual(value["token"]["token_type"], "Bearer")
        self.assertAlmostEqual(discovery.parse_expiry(value["token"]["expiry"]), 2_000_000_000)

    def test_without_a_refresh_token_there_is_nothing_to_import(self) -> None:
        record = tools_record("a@x.com")
        record["token"] = {"access_token": "at"}
        self.assertIsNone(discovery.slot_value_from_tools(record))


class LocateTest(unittest.TestCase):
    def test_finds_data_folders_by_name_and_content(self) -> None:
        root = temp_dir(self)
        write_tools_dir(root / ".antigravity_tools_copy", [tools_record("a@x.com")])
        (root / "antigravity-notes").mkdir()  # right name, wrong content
        token = root / ".gemini-work" / discovery.TOKEN_FILE
        token.parent.mkdir(parents=True)
        token.write_text(make_login("b@x.com"), encoding="utf-8")

        roots = discovery.search_roots({"APPDATA": str(root)}, home=root)
        self.assertEqual(
            [p.name for p in discovery.find_tools_dirs(roots) if p.parent == root],
            [".antigravity_tools_copy"],
        )
        self.assertIn(root / ".gemini-work", discovery.find_gemini_dirs(roots))


class DiscoverAndImportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = temp_dir(self)
        self.keychain = MemoryKeychain(
            {
                (SLOT_SERVICE, SLOT_ACCOUNT): make_login("live@x.com"),
                (BACKUP_SERVICE, "pooled@x.com"): make_login("pooled@x.com"),
            }
        )
        self.store = AccountStore(self.keychain, self.tmp / "slot.lock")
        self.accounts_file = self.tmp / "accounts.txt"
        self.accounts_file.write_text("pooled@x.com\n", encoding="utf-8")
        now = int(time.time())
        tools = write_tools_dir(
            self.tmp / "tools",
            [
                tools_record("pooled@x.com"),
                tools_record("new@x.com", expiry=now - 10),
                tools_record("banned@x.com", banned=True),
                tools_record("live@x.com", expiry=now + 3000),
            ],
        )
        newer = self.tmp / "gemini" / discovery.TOKEN_FILE
        newer.parent.mkdir(parents=True)
        newer.write_text(
            json.dumps(
                {
                    "token": {"refresh_token": "rt-newer", "expiry": "2099-01-01T00:00:00Z"},
                    "id_token_email": "new@x.com",
                }
            ),
            encoding="utf-8",
        )
        self.places = discovery.Places([tools], [self.tmp / "gemini"])

    def _discover(self) -> dict[str, discovery.Candidate]:
        found = discovery.discover(self.store, self.places, self.accounts_file)
        return {candidate.email: candidate for candidate in found}

    def test_one_candidate_per_email_with_status_and_sources(self) -> None:
        found = self._discover()
        self.assertEqual(sorted(found), ["banned@x.com", "live@x.com", "new@x.com", "pooled@x.com"])
        self.assertEqual(found["pooled@x.com"].status, discovery.STATUS_IN_POOL)
        self.assertEqual(found["banned@x.com"].status, discovery.STATUS_BLOCKED)
        self.assertEqual(
            found["live@x.com"].sources, [discovery.SOURCE_TOOLS, discovery.SOURCE_SLOT]
        )
        self.assertEqual(found["new@x.com"].status, discovery.STATUS_NEW)

    def test_candidates_never_carry_tokens(self) -> None:
        text = json.dumps([c.to_json() for c in self._discover().values()])
        self.assertNotIn("rt-", text)

    def test_import_takes_the_freshest_login_and_allows_banned_accounts(self) -> None:
        imported = discovery.import_accounts(
            ["new@x.com", "banned@x.com", "pooled@x.com"],
            self.store,
            self.places,
            self.accounts_file,
        )
        self.assertEqual(imported, ["banned@x.com", "new@x.com"])
        backup = self.store.backup_raw("new@x.com")
        assert backup is not None
        self.assertEqual(parse_login(backup).refresh_token, "rt-newer")
        self.assertEqual(
            load_accounts(self.accounts_file), ["pooled@x.com", "banned@x.com", "new@x.com"]
        )

    def test_import_all_brings_every_non_pooled_account_and_is_repeatable(self) -> None:
        first = discovery.import_accounts(None, self.store, self.places, self.accounts_file)
        self.assertEqual(first, ["banned@x.com", "live@x.com", "new@x.com"])
        again = discovery.import_accounts(None, self.store, self.places, self.accounts_file)
        self.assertEqual(again, [])
        self.assertEqual(self._discover()["live@x.com"].status, discovery.STATUS_IN_POOL)
        self.assertEqual(self._discover()["banned@x.com"].status, discovery.STATUS_IN_POOL)


if __name__ == "__main__":
    unittest.main()
