"""Signing Antigravity Desktop, IDE, and ACP Plugin in, and starting them."""

from __future__ import annotations

import base64
import io
import json
import sqlite3
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from agylib import cli_core, ide, pbwire
from agylib.accounts import BACKUP_SERVICE, SLOT_ACCOUNT, SLOT_SERVICE, AccountStore, email_of
from agylib.google_api import HttpReply, Transport
from agylib.ide_state import (
    BACKUP_SUFFIX,
    IdeLogin,
    inject_login,
    oauth_token_info,
    read_acp_refresh_token,
    signed_in_email,
)
from agylib.osapi.credstore import MemoryKeychain
from tests.helpers import make_login, temp_dir

PREFIX = "antigravityUnifiedStateSync."


def topic(key: str, row: str, *more: tuple[str, str]) -> str:
    data = pbwire.topic_entry(key, row) + b"".join(pbwire.topic_entry(k, v) for k, v in more)
    return base64.b64encode(data).decode()


def make_db(path: Path, email: str = "old@x.com") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    status = pbwire.b64(pbwire.string_field(3, email) + pbwire.string_field(7, email))
    old = IdeLogin(email, "ya29.old", "1//old", 1)
    credentials = json.dumps(
        {"client_id": "cid", "access_token": "ya29.old", "refresh_token": "1//old"}
    )
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)")
        rows = {
            PREFIX + "userStatus": topic("userStatusSentinelKey", status),
            PREFIX + "oauthToken": topic(
                "oauthTokenInfoSentinelKey", pbwire.b64(oauth_token_info(old)), ("other", "keep")
            ),
            PREFIX + "accessToken": topic("tokenSentinelKey", "ya29.old"),
            PREFIX + "oauthCredentials": topic("oauthToken", credentials),
            "jetskiStateSync.agentManagerInitState": "stale",
        }
        db.executemany("INSERT INTO ItemTable VALUES (?, ?)", rows.items())
    return path


def read(path: Path, key: str) -> str | None:
    with sqlite3.connect(path) as db:
        row = db.execute("SELECT value FROM ItemTable WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def row_of(path: Path, key: str, sentinel: str) -> str | None:
    stored = read(path, PREFIX + key)
    return pbwire.topic_row(base64.b64decode(stored), sentinel) if stored else None


class InjectTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = make_db(temp_dir(self) / "state.vscdb")
        self.login = IdeLogin("new@x.com", "ya29.new", "1//new", 1_900_000_000, "idtok")

    def test_every_login_row_names_the_new_account(self) -> None:
        backup = inject_login(self.db, self.login)
        self.assertTrue(backup.name.endswith(BACKUP_SUFFIX))
        self.assertEqual(signed_in_email(self.db), "new@x.com")
        self.assertEqual(signed_in_email(backup), "old@x.com")
        info = base64.b64decode(row_of(self.db, "oauthToken", "oauthTokenInfoSentinelKey") or "")
        self.assertEqual(info, oauth_token_info(self.login))
        self.assertEqual(row_of(self.db, "oauthToken", "other"), "keep")
        self.assertEqual(row_of(self.db, "accessToken", "tokenSentinelKey"), "ya29.new")
        credentials = json.loads(row_of(self.db, "oauthCredentials", "oauthToken") or "{}")
        self.assertEqual(credentials["refresh_token"], "1//new")
        self.assertEqual(credentials["client_id"], "cid")
        self.assertEqual(read(self.db, "jetski.onboarding.lastLoginUsername"), "new@x.com")
        self.assertIsNone(read(self.db, "jetskiStateSync.agentManagerInitState"))

    def test_token_info_fields_follow_antigravity_tools(self) -> None:
        parsed = {
            number: value for number, value, _raw in pbwire.fields(oauth_token_info(self.login))
        }
        self.assertEqual(parsed[1], b"ya29.new")
        self.assertEqual(parsed[2], b"Bearer")
        self.assertEqual(parsed[3], b"1//new")
        self.assertEqual(parsed[5], b"idtok")
        expiry = {n: v for n, v, _r in pbwire.fields(parsed[4])}  # type: ignore[arg-type]
        self.assertEqual(expiry[1], 1_900_000_000)


class ProcessClassificationTest(unittest.TestCase):
    def test_distinguishes_classic_ide_manager_and_unrelated(self) -> None:
        self.assertEqual(
            ide.classify_process("Antigravity.exe", r"C:\Programs\antigravity\Antigravity.exe"),
            "classic",
        )
        self.assertEqual(
            ide.classify_process(
                "Antigravity IDE.exe", r"C:\Programs\Antigravity IDE\Antigravity IDE.exe"
            ),
            "ide",
        )
        self.assertEqual(
            ide.classify_process(
                "Antigravity.exe",
                r"D:\Custom\Antigravity.exe",
                args_str=r'--user-data-dir="C:\Users\me\AppData\Roaming\Antigravity IDE"',
            ),
            "ide",
        )
        self.assertEqual(
            ide.classify_process(
                "antigravity-tools.exe", r"D:\app\Antigravity Tools\antigravity-tools.exe"
            ),
            "manager",
        )
        self.assertEqual(
            ide.classify_process(
                "agy-manager.exe", r"C:\Users\me\AppData\Local\Agy\agy-manager.exe"
            ),
            "manager",
        )
        self.assertEqual(
            ide.classify_process(
                "code.exe", r"C:\VSCode\Code.exe", args_str=r"D:\antigravity-repo"
            ),
            "unrelated",
        )


class FakeTransport(Transport):
    def __init__(self) -> None:
        pass

    def post(self, url: str, body: bytes, headers: dict[str, str]) -> HttpReply:
        return HttpReply(200, b'{"access_token": "ya29.fresh", "expires_in": 3599}')


class OpenClientTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = temp_dir(self)
        exe = self.root / "app" / "Antigravity.exe"
        exe.parent.mkdir()
        exe.write_bytes(b"")
        self.install = ide.IdeInstall(exe, self.root / "data", target="classic", version="1.19.0")
        make_db(self.install.state_db)

        ide_exe = self.root / "ide" / "Antigravity IDE.exe"
        ide_exe.parent.mkdir()
        ide_exe.write_bytes(b"")
        self.ide_install = ide.IdeInstall(
            ide_exe, self.root / "ide-data", target="ide", version="2.6.0"
        )
        make_db(self.ide_install.state_db)

        self.gemini_dir = self.root / ".gemini"
        keychain = MemoryKeychain(
            {
                (SLOT_SERVICE, SLOT_ACCOUNT): make_login("a@x.com"),
                (BACKUP_SERVICE, "b@x.com"): make_login("b@x.com"),
            }
        )
        self.store = AccountStore(keychain, self.root / "slot.lock")
        patches = {
            "running_pids": mock.patch.object(ide, "running_pids", return_value=[]),
            "language_server_pids": mock.patch.object(ide, "language_server_pids", return_value=[]),
            "close": mock.patch.object(ide, "close", return_value=True),
            "start": mock.patch.object(ide, "start", return_value=42),
            "proxy": mock.patch.object(ide, "effective_proxy_url", return_value=None),
        }
        self.patches = patches
        self.mocks = {name: patch.start() for name, patch in patches.items()}
        for patch in patches.values():
            self.addCleanup(patch.stop)

    def test_classic_v1_switches_sqlite_and_leaves_slot_alone(self) -> None:
        slot = self.store.slot_raw()
        result = ide.open_client(
            self.store,
            "b@x.com",
            target="classic",
            install=self.install,
            transport=FakeTransport(),
            gemini_dir=self.gemini_dir,
        )
        self.assertEqual(result["switched"], True)
        self.assertEqual(result["hot_switched"], False)
        self.assertEqual(signed_in_email(self.install.state_db), "b@x.com")
        self.assertTrue((self.gemini_dir / "jetski-standalone-oauth-token").is_file())
        self.mocks["start"].assert_called_once()
        self.assertEqual(self.store.slot_raw(), slot)

    def test_switch_only_replaces_the_sign_in_without_starting(self) -> None:
        result = ide.open_client(
            self.store,
            "b@x.com",
            target="classic",
            install=self.install,
            transport=FakeTransport(),
            gemini_dir=self.gemini_dir,
            launch=False,
        )
        self.assertEqual((result["switched"], result["started"]), (True, False))
        self.assertEqual(signed_in_email(self.install.state_db), "b@x.com")
        self.mocks["start"].assert_not_called()

    def test_switch_only_with_nothing_to_switch_does_nothing(self) -> None:
        ide.open_client(self.store, None, target="classic", install=self.install, launch=False)
        self.mocks["start"].assert_not_called()

    def test_switch_only_still_hot_switches_a_running_client(self) -> None:
        self.mocks["running_pids"].return_value = [100]
        self.mocks["language_server_pids"].side_effect = [[201], [305]]
        with mock.patch.object(ide.procs, "kill"), mock.patch.object(ide.time, "sleep"):
            result = ide.open_client(
                self.store,
                "b@x.com",
                target="ide",
                install=self.ide_install,
                transport=FakeTransport(),
                gemini_dir=self.gemini_dir,
                launch=False,
            )
        self.assertEqual(result["hot_switched"], True)
        self.mocks["start"].assert_not_called()

    def test_switch_only_never_restarts_a_running_client_it_cannot_hot_switch(self) -> None:
        self.mocks["running_pids"].return_value = [100]
        with (
            mock.patch.object(ide, "hot_switch", return_value=False),
            self.assertRaises(ide.IdeError),
        ):
            ide.open_client(
                self.store,
                "b@x.com",
                target="classic",
                install=self.install,
                transport=FakeTransport(),
                gemini_dir=self.gemini_dir,
                launch=False,
            )
        self.mocks["close"].assert_not_called()
        self.mocks["start"].assert_not_called()

    def test_classic_v2_and_ide_dual_write_keyring_and_sqlite(self) -> None:
        v2 = ide.IdeInstall(
            self.install.exe, self.install.data_dir, target="classic", version="2.34.0"
        )
        result = ide.open_client(
            self.store,
            "b@x.com",
            target="classic",
            install=v2,
            transport=FakeTransport(),
            gemini_dir=self.gemini_dir,
        )
        self.assertEqual(result["switched"], True)
        self.assertEqual(signed_in_email(v2.state_db), "b@x.com")
        self.assertEqual(email_of(self.store.slot_raw() or ""), "b@x.com")

        # Now switch Antigravity IDE: also dual-writes SQLite + Keyring + fallback files.
        result_ide = ide.open_client(
            self.store,
            "b@x.com",
            target="ide",
            install=self.ide_install,
            transport=FakeTransport(),
            gemini_dir=self.gemini_dir,
        )
        self.assertEqual(result_ide["target"], "ide")
        self.assertEqual(result_ide["switched"], True)
        self.assertEqual(signed_in_email(self.ide_install.state_db), "b@x.com")
        self.assertEqual(email_of(self.store.slot_raw() or ""), "b@x.com")

    def test_hot_switch_restarts_only_language_server_without_closing_window(self) -> None:
        self.mocks["running_pids"].return_value = [100]
        self.mocks["language_server_pids"].side_effect = [[201], [305]]
        with (
            mock.patch.object(ide.procs, "kill") as kill_proc,
            mock.patch.object(ide.time, "sleep"),
        ):
            result = ide.open_client(
                self.store,
                "b@x.com",
                target="ide",
                install=self.ide_install,
                transport=FakeTransport(),
                gemini_dir=self.gemini_dir,
            )
        self.assertEqual(result["switched"], True)
        self.assertEqual(result["hot_switched"], True)
        self.assertEqual(result["started"], False)
        kill_proc.assert_called_once_with(201, force=True)
        self.mocks["close"].assert_not_called()
        self.mocks["start"].assert_not_called()
        self.assertEqual(signed_in_email(self.ide_install.state_db), "b@x.com")

    def test_running_client_that_will_not_quit_is_never_killed(self) -> None:
        self.mocks["running_pids"].return_value = [7]
        self.mocks["close"].return_value = False
        with self.assertRaises(ide.IdeError):
            ide.open_client(
                self.store,
                "b@x.com",
                target="classic",
                install=self.install,
                transport=FakeTransport(),
                gemini_dir=self.gemini_dir,
            )
        self.mocks["start"].assert_not_called()

    def test_a_forced_switch_ends_a_client_that_will_not_quit(self) -> None:
        self.mocks["running_pids"].return_value = [7]
        self.mocks["close"].return_value = False
        with mock.patch.object(ide, "force_close", return_value=True) as force_close:
            result = ide.open_client(
                self.store,
                "b@x.com",
                target="classic",
                install=self.install,
                transport=FakeTransport(),
                gemini_dir=self.gemini_dir,
                force=True,
            )
        force_close.assert_called_once_with(self.install)
        self.assertEqual(ide.signed_in_email(self.install.state_db), "b@x.com")
        self.assertTrue(result["started"])
        self.mocks["start"].assert_called_once()

    def test_force_close_ends_the_whole_tree(self) -> None:
        with (
            mock.patch.object(ide, "running_pids", side_effect=[[7, 8], []]),
            mock.patch.object(ide.procs, "kill_tree") as kill_tree,
        ):
            self.assertTrue(ide.force_close(self.install, timeout=1))
        self.assertEqual([call.args[0] for call in kill_tree.call_args_list], [7, 8])

    def test_a_failed_switch_after_close_reopens_the_client_as_it_was(self) -> None:
        self.mocks["running_pids"].return_value = [7]
        with (
            mock.patch.object(ide, "hot_switch", return_value=False),
            mock.patch.object(ide, "inject_login", side_effect=sqlite3.OperationalError("locked")),
            self.assertRaises(ide.IdeError),
        ):
            ide.open_client(
                self.store,
                "b@x.com",
                target="classic",
                install=self.install,
                transport=FakeTransport(),
                gemini_dir=self.gemini_dir,
            )
        self.mocks["start"].assert_called_once()

    def test_close_only_asks_politely(self) -> None:
        self.patches["close"].stop()
        with (
            mock.patch.object(ide, "running_pids", side_effect=[[7], []]),
            mock.patch.object(ide, "_ask_to_quit") as ask,
            mock.patch.object(ide.procs, "kill_tree") as kill,
        ):
            self.assertTrue(ide.close(self.install, timeout=1))
        ask.assert_called_once_with(7)
        kill.assert_not_called()

    def test_already_running_on_that_account_is_left_as_is(self) -> None:
        self.mocks["running_pids"].return_value = [7]
        result = ide.open_client(self.store, "old@x.com", target="classic", install=self.install)
        self.assertEqual(result["started"], False)
        self.assertEqual(result["switched"], False)
        self.mocks["start"].assert_not_called()

    def test_acp_switch_writes_token_and_restarts_server(self) -> None:
        acp_dir = self.root / "antigravity-acp"
        with (
            mock.patch.object(ide, "acp_server_pids", return_value=[501]),
            mock.patch.object(ide.procs, "kill") as kill_proc,
        ):
            result = ide.open_client(
                self.store,
                "b@x.com",
                target="acp",
                acp_dir=acp_dir,
                transport=FakeTransport(),
            )
        self.assertEqual(result["target"], "acp")
        self.assertEqual(result["switched"], True)
        self.assertEqual(result["hot_switched"], True)
        self.assertTrue(read_acp_refresh_token(acp_dir))
        settings = json.loads((acp_dir / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["auth"]["type"], "oauth-personal")
        kill_proc.assert_called_once_with(501, force=True)

    def test_missing_client_is_explained(self) -> None:
        with mock.patch.object(ide, "locate", return_value=None), self.assertRaises(ide.IdeError):
            ide.open_client(self.store, "b@x.com", target="ide")

    def test_locate_prefers_env_override_for_classic_and_ide(self) -> None:
        env_classic = {
            "AGY_CLIENT_EXE": str(self.install.exe),
            "AGY_CLIENT_DATA_DIR": str(self.install.data_dir),
        }
        found_classic = ide.locate(env_classic, target="classic", check_running=False)
        self.assertIsNotNone(found_classic)
        assert found_classic is not None
        self.assertEqual(found_classic.exe, self.install.exe)
        self.assertEqual(found_classic.data_dir, self.install.data_dir)

        env_ide = {
            "AGY_IDE_EXE": str(self.ide_install.exe),
            "AGY_IDE_DATA_DIR": str(self.ide_install.data_dir),
        }
        found_ide = ide.locate(env_ide, target="ide", check_running=False)
        self.assertIsNotNone(found_ide)
        assert found_ide is not None
        self.assertEqual(found_ide.exe, self.ide_install.exe)
        self.assertEqual(found_ide.target, "ide")


class CliCoreIntegrationTest(unittest.TestCase):
    def test_no_extra_ide_subcommands_and_clients_live_in_accounts_and_launch(self) -> None:
        parser = cli_core._parser()
        subparsers = next(
            a for a in parser._actions if hasattr(a, "choices") and isinstance(a.choices, dict)
        )
        choices = set(subparsers.choices.keys())  # type: ignore[union-attr]
        self.assertNotIn("ide-status", choices)
        self.assertNotIn("ide-open", choices)
        self.assertIn("accounts", choices)
        self.assertIn("launch", choices)

        root = temp_dir(self)
        accounts_file = root / "accounts"
        accounts_file.write_text("b@x.com\n", encoding="utf-8")
        exe = root / "Antigravity IDE.exe"
        exe.write_bytes(b"")
        ide_install = ide.IdeInstall(exe, root / "ide-data", target="ide", version="2.6.0")
        make_db(ide_install.state_db, "old@x.com")

        store = AccountStore(
            MemoryKeychain({(BACKUP_SERVICE, "b@x.com"): make_login("b@x.com")}),
            root / "slot.lock",
        )
        env = cli_core.Environment(
            store=store,
            accounts_file=accounts_file,
            manual_only_file=root / "manual",
            cache_path=root / "quota.json",
            models_cache=root / "models.json",
            client_installs={"classic": None, "ide": ide_install},
            acp_dir=root / "missing-acp",
        )

        buf = io.StringIO()
        with (
            mock.patch.object(ide, "running_pids", return_value=[]),
            mock.patch.object(ide, "acp_server_pids", return_value=[]),
            redirect_stdout(buf),
        ):
            rc = cli_core.main(["accounts"], env)
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue().strip())
        self.assertIn("clients", payload)
        self.assertTrue(payload["clients"]["ide"]["installed"])
        self.assertEqual(payload["clients"]["ide"]["email"], "old@x.com")

        buf2 = io.StringIO()
        with (
            mock.patch.object(
                ide,
                "open_client",
                return_value={
                    "target": "ide",
                    "started": True,
                    "switched": True,
                    "email": "b@x.com",
                },
            ) as open_mock,
            redirect_stdout(buf2),
        ):
            rc2 = cli_core.main(["launch", "--target", "ide", "--account=b@x.com"], env)
        self.assertEqual(rc2, 0)
        open_mock.assert_called_once()
        last = json.loads(buf2.getvalue().strip().splitlines()[-1])
        self.assertEqual(last["target"], "ide")
        self.assertEqual(last["switched"], True)


if __name__ == "__main__":
    unittest.main()
