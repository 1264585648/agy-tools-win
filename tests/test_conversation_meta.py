"""Tracking active conversation ids, titles, and activity from agy logs and summaries DB."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agylib.accounts import AccountStore
from agylib.catalog import ModelCatalog
from agylib.conversation_meta import (
    ConversationLogTail,
    ConversationMeta,
    SummaryReader,
    app_data_dir_from_transcript,
)
from agylib.journal import Journal
from agylib.launch import Anchor
from agylib.session_status import SessionStatus
from agylib.supervisor import Supervisor
from tests.support import ACCOUNTS, FAKE_AGY, TEST_SETTINGS, FileKeychain, write_plan


def _create_summaries_db(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    db_path = directory / "conversation_summaries.db"
    with contextlib.closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS conversation_summaries ("
            "conversation_id TEXT PRIMARY KEY, "
            "title TEXT NOT NULL DEFAULT '', "
            "preview TEXT NOT NULL DEFAULT '', "
            "status TEXT NOT NULL DEFAULT '')"
        )
    return db_path


def _upsert_summary(db_path: Path, conv_id: str, title: str, preview: str, status: str) -> None:
    with contextlib.closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute(
            "INSERT OR REPLACE INTO conversation_summaries "
            "(conversation_id, title, preview, status) VALUES (?, ?, ?, ?)",
            (conv_id, title, preview, status),
        )


class ConversationLogTailTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.log = Path(self._tmp.name) / "agy.log"

    def test_ignores_reconcile_noise_and_tracks_latest_conversation(self) -> None:
        tail = ConversationLogTail(self.log)
        self.assertIsNone(tail.poll())

        self.log.write_text(
            "I1124 09:29:52 common.go:215] CLI app data directory: /tmp/agy-cli\n"
            "E1124 09:29:52 errorreport.go:282] [Summaries] failed to generate summary for "
            "00000000-0000-0000-0000-000000000001 while reconciling\n",
            encoding="utf-8",
        )
        self.assertIsNone(tail.poll())
        self.assertEqual(tail.app_data_dir, Path("/tmp/agy-cli"))

        with self.log.open("a", encoding="utf-8") as handle:
            handle.write(
                "I1124 09:30:18 server.go:1269] Created conversation "
                "11111111-2222-3333-4444-555555555555\n"
                "I1124 09:31:00 conversation_manager.go:1269] Streaming conversation "
                "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee\n"
            )
        self.assertEqual(tail.poll(), "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
        self.assertIsNone(tail.poll())

    def test_handles_partial_lines_and_truncation(self) -> None:
        tail = ConversationLogTail(self.log)
        self.log.write_text(
            "I1124 09:30:18 server.go:1269] noise before Created conversation "
            "11111111-1111-1111-1111-111111111111",
            encoding="utf-8",
        )
        self.assertIsNone(tail.poll())
        with self.log.open("a", encoding="utf-8") as handle:
            handle.write("\n")
        self.assertEqual(tail.poll(), "11111111-1111-1111-1111-111111111111")

        # Truncated file (shorter than previous offset) resets offset cleanly.
        self.log.write_text(
            "Streaming conversation 22222222-2222-2222-2222-222222222222\n",
            encoding="utf-8",
        )
        self.assertEqual(tail.poll(), "22222222-2222-2222-2222-222222222222")


class SummaryReaderTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_reads_title_preview_fallback_and_activity_with_cache(self) -> None:
        db = _create_summaries_db(self.root)
        _upsert_summary(db, "c1", "", "修复\n  登录态问题", "CASCADE_RUN_STATUS_RUNNING")

        reader = SummaryReader(self.root)
        self.assertEqual(reader.read(""), None)
        self.assertEqual(reader.read("c1"), ConversationMeta("修复 登录态问题", "busy"))

        # Unchanged file stamp skips opening SQLite again.
        with mock.patch("agylib.conversation_meta.sqlite3.connect") as connect:
            self.assertEqual(reader.read("c1"), ConversationMeta("修复 登录态问题", "busy"))
            connect.assert_not_called()

        # Updated DB transitions to formal title and idle state.
        _upsert_summary(db, "c1", "修复登录态", "修复\n  登录态问题", "CASCADE_RUN_STATUS_IDLE")
        self.assertEqual(reader.read("c1"), ConversationMeta("修复登录态", "idle"))

    def test_missing_or_corrupt_db_degrades_gracefully(self) -> None:
        reader = SummaryReader(self.root)
        self.assertIsNone(reader.read("c1"))
        (self.root / "conversation_summaries.db").write_text("not sqlite", encoding="utf-8")
        self.assertIsNone(reader.read("c1"))

    def test_derives_app_data_dir_from_transcript_path(self) -> None:
        path = "/Users/u/.gemini/antigravity-cli/brain/abc/.system_generated/logs/transcript.jsonl"
        self.assertEqual(
            app_data_dir_from_transcript(path), Path("/Users/u/.gemini/antigravity-cli")
        )
        self.assertIsNone(app_data_dir_from_transcript(""))

    def test_recent_conversations_decodes_workspaces_and_skips_killed(self) -> None:
        db_path = self.root / "conversation_summaries.db"
        with contextlib.closing(sqlite3.connect(db_path)) as conn, conn:
            conn.execute(
                "CREATE TABLE conversation_summaries ("
                "conversation_id TEXT PRIMARY KEY, "
                "title TEXT NOT NULL DEFAULT '', "
                "preview TEXT NOT NULL DEFAULT '', "
                "workspace_uris TEXT NOT NULL DEFAULT '', "
                "killed INTEGER NOT NULL DEFAULT 0, "
                "last_modified_time TEXT NOT NULL DEFAULT '')"
            )
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "c-old",
                    "旧会话",
                    "旧会话",
                    '["file:///Users/me/old%20dir"]',
                    0,
                    "2026-11-24 01:00:00+00:00",
                ),
            )
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "c-killed",
                    "已删除",
                    "已删除",
                    '["file:///Users/me/gone"]',
                    1,
                    "2026-11-24 03:00:00+00:00",
                ),
            )
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "c-new",
                    "",
                    "最新问题",
                    '["file:///Users/me/work"]',
                    0,
                    "2026-11-24 02:00:00+00:00",
                ),
            )

        items = SummaryReader(self.root).recent(limit=10)
        self.assertEqual([item.conversation_id for item in items], ["c-new", "c-old"])
        self.assertEqual(items[0].title, "最新问题")
        self.assertEqual(items[0].cwd, "/Users/me/work")
        self.assertEqual(items[1].cwd, "/Users/me/old dir")
        self.assertGreater(items[0].updated_at, items[1].updated_at)


class SupervisorMetaSyncTest(unittest.TestCase):
    def test_supervisor_syncs_title_and_activity_into_status_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            app_data = tmp / "cli-data"
            db = _create_summaries_db(app_data)
            conv_id = "11111111-2222-3333-4444-555555555555"
            _upsert_summary(
                db, conv_id, "优化左侧会话列表", "优化左侧会话列表", "CASCADE_RUN_STATUS_RUNNING"
            )

            keychain = FileKeychain(tmp / "keychain.json")
            keychain.seed(ACCOUNTS, live="a@x.com")
            store = AccountStore(keychain, tmp / "slot.lock")
            status_file = tmp / "status.json"
            log_file = tmp / "agy.log"
            plan = write_plan(
                tmp,
                [
                    {
                        "events": [
                            {
                                "after": 0.15,
                                "reason": "NO_TOOL_CALL",
                                "conversation_id": conv_id,
                            }
                        ],
                        "exit_after": 0.35,
                    }
                ],
            )
            supervisor = Supervisor(
                agy_bin=FAKE_AGY,
                store=store,
                pool=lambda: ACCOUNTS,
                pick=lambda *_: None,
                catalog=ModelCatalog,
                journal=Journal(tmp / "journal.log"),
                events_dir=tmp / "events",
                settings=TEST_SETTINGS,
                anchor=Anchor("a@x.com", log_file),
                pinned=True,
                status=SessionStatus(status_file, "pinned", ""),
                say=lambda _: None,
                app_data_dir=app_data,
            )
            with mock.patch.dict("os.environ", {"FAKE_AGY_PLAN": str(plan)}):
                code = supervisor.run([])

            self.assertEqual(code, 0)
            payload = json.loads(status_file.read_text(encoding="utf-8"))
            self.assertEqual(payload["conversation_id"], conv_id)
            self.assertEqual(payload["title"], "优化左侧会话列表")
            self.assertEqual(payload["activity"], "busy")


if __name__ == "__main__":
    unittest.main()
