"""Refresh tokens: reading them per account, exporting, parsing pasted text, importing."""

from __future__ import annotations

import base64
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from agylib import cli_core, tokens
from agylib.accounts import (
    BACKUP_SERVICE,
    SLOT_ACCOUNT,
    SLOT_SERVICE,
    AccountStore,
    load_accounts,
    parse_login,
)
from agylib.google_api import HttpReply
from agylib.osapi.credstore import MemoryKeychain
from tests.helpers import make_login, temp_dir

RT_A = "1//0gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA-a"
RT_B = "1//0gBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB_b"


def _id_token(email: str) -> str:
    body = base64.urlsafe_b64encode(json.dumps({"email": email}).encode()).decode().rstrip("=")
    return f"h.{body}.s"


class FakeTransport:
    """Google's token endpoint: each known refresh token belongs to one e-mail."""

    def __init__(self, owners: dict[str, str], *, with_id_token: bool = True) -> None:
        self.owners = owners
        self.with_id_token = with_id_token

    def post(self, _url: str, body: bytes, _headers: dict[str, str]) -> HttpReply:
        form = dict(part.split("=", 1) for part in body.decode().split("&"))
        token = form["refresh_token"].replace("%2F", "/")
        email = self.owners.get(token)
        if email is None:
            return HttpReply(400, json.dumps({"error": "invalid_grant"}).encode())
        answer: dict[str, object] = {"access_token": f"at-{email}", "expires_in": 3599}
        if self.with_id_token:
            answer["id_token"] = _id_token(email)
        return HttpReply(200, json.dumps(answer).encode())

    def get(self, _url: str, headers: dict[str, str]) -> HttpReply:
        email = headers["Authorization"].removeprefix("Bearer at-")
        return HttpReply(200, json.dumps({"email": email}).encode())


class Fixture:
    def __init__(self, test: unittest.TestCase) -> None:
        self.dir = temp_dir(test)
        self.keychain = MemoryKeychain()
        self.store = AccountStore(self.keychain, self.dir / "lock")
        self.accounts_file = self.dir / "accounts"

    def add(self, email: str, refresh: str) -> None:
        self.keychain.write(BACKUP_SERVICE, email, make_login(email, refresh))
        with self.accounts_file.open("a", encoding="utf-8") as handle:
            handle.write(f"{email}\n")


class AccountTokensTest(unittest.TestCase):
    def setUp(self) -> None:
        self.fx = Fixture(self)
        self.fx.add("a@x.com", RT_A)
        self.fx.add("b@x.com", RT_B)

    def test_every_account_when_none_is_named(self) -> None:
        found = tokens.account_tokens(self.fx.store, [], self.fx.accounts_file)
        self.assertEqual(
            [(t.email, t.refresh_token) for t in found], [("a@x.com", RT_A), ("b@x.com", RT_B)]
        )

    def test_only_the_named_accounts(self) -> None:
        found = tokens.account_tokens(self.fx.store, ["b@x.com"], self.fx.accounts_file)
        self.assertEqual([t.email for t in found], ["b@x.com"])

    def test_matches_the_email_whatever_its_case(self) -> None:
        found = tokens.account_tokens(self.fx.store, ["B@X.com"], self.fx.accounts_file)
        self.assertEqual([t.email for t in found], ["b@x.com"])

    def test_an_unknown_account_is_refused(self) -> None:
        with self.assertRaises(tokens.TokenError):
            tokens.account_tokens(self.fx.store, ["nobody@x.com"], self.fx.accounts_file)

    def test_falls_back_to_the_slot_for_the_signed_in_account(self) -> None:
        self.fx.keychain.delete(BACKUP_SERVICE, "a@x.com")
        self.fx.keychain.write(SLOT_SERVICE, SLOT_ACCOUNT, make_login("a@x.com", "1//slot-token"))
        found = tokens.account_tokens(self.fx.store, ["a@x.com"], self.fx.accounts_file)
        self.assertEqual(found[0].refresh_token, "1//slot-token")

    def test_export_writes_an_importable_array(self) -> None:
        out = self.fx.dir / "sub" / "rt.json"
        found = tokens.account_tokens(self.fx.store, [], self.fx.accounts_file)
        self.assertEqual(tokens.export_tokens(found, out), 2)
        written = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(
            written,
            [
                {"email": "a@x.com", "refresh_token": RT_A},
                {"email": "b@x.com", "refresh_token": RT_B},
            ],
        )
        self.assertEqual(tokens.parse_token_text(out.read_text(encoding="utf-8")), [RT_A, RT_B])

    def test_export_writes_plain_text_lines_for_txt(self) -> None:
        out = self.fx.dir / "rt.txt"
        found = tokens.account_tokens(self.fx.store, [], self.fx.accounts_file)
        self.assertEqual(tokens.export_tokens(found, out), 2)
        self.assertEqual(out.read_text(encoding="utf-8").splitlines(), [RT_A, RT_B])

    def test_export_of_nothing_is_refused(self) -> None:
        with self.assertRaises(tokens.TokenError):
            tokens.export_tokens([], self.fx.dir / "rt.json")


class ParseTokenTextTest(unittest.TestCase):
    def test_plain_lines_and_noise(self) -> None:
        text = f"账号一：{RT_A}\n\n  {RT_B}  \n{RT_A}\n"
        self.assertEqual(tokens.parse_token_text(text), [RT_A, RT_B])

    def test_antigravity_tools_records(self) -> None:
        text = json.dumps({"accounts": [{"email": "a", "token": {"refresh_token": RT_A}}]})
        self.assertEqual(tokens.parse_token_text(text), [RT_A])

    def test_json_list_of_strings(self) -> None:
        self.assertEqual(tokens.parse_token_text(json.dumps([RT_B])), [RT_B])

    def test_concatenated_antigravity_tools_files(self) -> None:
        a = json.dumps({"email": "a@x.com", "token": {"refresh_token": RT_A}})
        b = json.dumps({"email": "b@x.com", "token": {"refresh_token": RT_B}})
        self.assertEqual(tokens.parse_token_text(f"{a}\n{b}"), [RT_A, RT_B])

    def test_nothing_recognisable(self) -> None:
        self.assertEqual(tokens.parse_token_text("hello world"), [])


class ImportTokensTest(unittest.TestCase):
    def setUp(self) -> None:
        self.fx = Fixture(self)

    def _import(self, pasted: list[str], **transport: bool) -> list[tokens.ImportOutcome]:
        fake = FakeTransport({RT_A: "a@x.com", RT_B: "b@x.com"}, **transport)
        return tokens.import_tokens(
            pasted,
            self.fx.store,
            self.fx.accounts_file,
            transport_factory=lambda: fake,  # type: ignore[arg-type,return-value]
        )

    def test_saves_a_login_agy_understands(self) -> None:
        [outcome] = self._import([RT_A])
        self.assertEqual((outcome.email, outcome.is_new, outcome.error), ("a@x.com", True, ""))
        self.assertEqual(load_accounts(self.fx.accounts_file), ["a@x.com"])
        login = parse_login(self.fx.store.backup_raw("a@x.com") or "")
        self.assertEqual((login.email, login.refresh_token), ("a@x.com", RT_A))

    def test_reads_the_email_from_userinfo_without_an_id_token(self) -> None:
        [outcome] = self._import([RT_B], with_id_token=False)
        self.assertEqual(outcome.email, "b@x.com")

    def test_a_dead_token_is_reported_and_the_rest_still_imported(self) -> None:
        dead = "1//0gDEADDEADDEADDEADDEADDEADDEAD"
        outcomes = self._import([dead, RT_A])
        self.assertEqual(outcomes[0].error, "令牌已失效或被撤销")
        self.assertEqual(outcomes[0].token_hint, f"…{dead[-6:]}")
        self.assertEqual(outcomes[1].email, "a@x.com")

    def test_an_existing_account_gets_the_new_login(self) -> None:
        self.fx.add("a@x.com", "1//old")
        [outcome] = self._import([RT_A])
        self.assertFalse(outcome.is_new)
        self.assertEqual(load_accounts(self.fx.accounts_file), ["a@x.com"])
        self.assertEqual(parse_login(self.fx.store.backup_raw("a@x.com") or "").refresh_token, RT_A)

    def test_keeps_the_pool_spelling_of_an_existing_account(self) -> None:
        self.fx.add("A@X.com", "1//old")
        [outcome] = self._import([RT_A])
        self.assertEqual((outcome.email, outcome.is_new), ("A@X.com", False))
        self.assertEqual(load_accounts(self.fx.accounts_file), ["A@X.com"])

    def test_keeps_the_paste_order_while_asking_google_in_parallel(self) -> None:
        outcomes = self._import([RT_B, RT_A])
        self.assertEqual([o.email for o in outcomes], ["b@x.com", "a@x.com"])

    def test_nothing_to_import_is_refused(self) -> None:
        with self.assertRaises(tokens.TokenError):
            self._import([])


class CommandTest(unittest.TestCase):
    def test_tokens_and_export_commands(self) -> None:
        fx = Fixture(self)
        fx.add("a@x.com", RT_A)
        env = cli_core.Environment(
            store=fx.store, accounts_file=fx.accounts_file, journal_file=fx.dir / "journal"
        )
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli_core.main(["tokens", "a@x.com"], env), 0)
            target = fx.dir / "rt.json"
            self.assertEqual(cli_core.main(["export-tokens", "--out", str(target)], env), 0)
            self.assertEqual(cli_core.main(["tokens", "ghost@x.com"], env), 1)
        lines = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(lines[0]["tokens"][0]["refresh_token"], RT_A)
        self.assertEqual(lines[1], {"exported": 1, "path": str(target)})
        self.assertIn("error", lines[2])
        self.assertTrue(Path(lines[1]["path"]).is_file())


if __name__ == "__main__":
    unittest.main()
