"""Track a session's active conversation id, title, and live run state.

[INPUT]
- agylib.session_status::SessionActivity (POS: 会话状态文件)
[OUTPUT]
- ConversationLogTail: 增量追踪 agy 日志里的当前对话 id 与数据目录
- SummaryReader: 只读查询 agy 的对话摘要库取得标题与运行态
- app_data_dir_from_transcript / normalize_title: 路径推导与标题规范化
[POS] 对话元数据。从 agy 启动日志与本地只读摘要库读取会话的对话 id、标题与执行状态。
"""

from __future__ import annotations

import contextlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

from agylib.session_status import SessionActivity

_ACTIVE_CONVERSATION = re.compile(r"(?:Created|Streaming) conversation ([0-9a-fA-F-]+)\b")
_APP_DATA_DIR = re.compile(r"CLI app data directory:\s*(.+)")
_RUNNING_STATUS = "CASCADE_RUN_STATUS_RUNNING"
_SQLITE_TIMEOUT_SECONDS = 0.05
_SUMMARIES_DB = "conversation_summaries.db"


@dataclass(frozen=True)
class ConversationMeta:
    title: str
    activity: SessionActivity


@dataclass(frozen=True)
class RecentConversation:
    conversation_id: str
    title: str
    cwd: str
    updated_at: float

    def to_json(self) -> dict[str, object]:
        return {
            "conversation_id": self.conversation_id,
            "title": self.title,
            "cwd": self.cwd,
            "updated_at": self.updated_at,
        }


def normalize_title(raw: str) -> str:
    """Collapse multi-line prompts or whitespace into one clean line for sidebar display."""
    return " ".join(raw.split())


def app_data_dir_from_transcript(transcript_path: str) -> Path | None:
    """Derive `<app_data_dir>` from `<app_data_dir>/brain/<id>/.system_generated/...`."""
    if not transcript_path:
        return None
    path = Path(transcript_path)
    for parent in path.parents:
        if parent.name == "brain" and parent.parent != parent:
            return parent.parent
    return None


class ConversationLogTail:
    """Incrementally reads an agy `--log-file` for the session's active conversation."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._offset = 0
        self._inode: int | None = None
        self.app_data_dir: Path | None = None

    def poll(self) -> str | None:
        """Return the latest conversation id reported since the previous poll, if any."""
        try:
            st = self._path.stat()
            if (self._inode is not None and st.st_ino != self._inode) or st.st_size < self._offset:
                self._offset = 0
            self._inode = st.st_ino
            with self._path.open("rb") as handle:
                handle.seek(self._offset)
                chunk = handle.read()
        except OSError:
            return None
        complete = chunk.rfind(b"\n") + 1
        if complete <= 0:
            return None
        self._offset += complete
        latest: str | None = None
        for line in chunk[:complete].decode("utf-8", "replace").splitlines():
            if self.app_data_dir is None:
                dir_match = _APP_DATA_DIR.search(line)
                if dir_match:
                    candidate = dir_match.group(1).strip()
                    if candidate:
                        self.app_data_dir = Path(candidate)
            conv_match = _ACTIVE_CONVERSATION.search(line)
            if conv_match:
                latest = conv_match.group(1)
        return latest


def _stat_stamp(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def _parse_workspace_cwd(raw_uris: object) -> str:
    if not isinstance(raw_uris, str) or not raw_uris:
        return ""
    try:
        parsed: object = json.loads(raw_uris)
    except ValueError:
        return ""
    if not isinstance(parsed, list):
        return ""
    for item in parsed:
        if isinstance(item, str) and item.startswith("file://"):
            return unquote(urlparse(item).path)
    return ""


def _parse_timestamp(raw_time: object) -> float:
    if not isinstance(raw_time, str) or not raw_time:
        return 0.0
    text = raw_time.strip()
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    with contextlib.suppress(ValueError):
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    return 0.0


class SummaryReader:
    """Reads `conversation_summaries.db` in read-only mode, skipping I/O when unchanged."""

    def __init__(self, app_data_dir: Path | None = None) -> None:
        self._app_data_dir = app_data_dir
        self._cached_stamp: tuple[object, ...] | None = None
        self._cached_meta: ConversationMeta | None = None

    def set_app_data_dir(self, directory: Path) -> None:
        if self._app_data_dir != directory:
            self._app_data_dir = directory
            self._cached_stamp = None

    def recent(self, limit: int = 20) -> list[RecentConversation]:
        if limit <= 0 or self._app_data_dir is None:
            return []
        db_path = self._app_data_dir / _SUMMARIES_DB
        if not db_path.is_file():
            return []
        uri = f"{db_path.resolve().as_uri()}?mode=ro"
        with contextlib.suppress(sqlite3.Error, OSError):
            with contextlib.closing(
                sqlite3.connect(uri, uri=True, timeout=_SQLITE_TIMEOUT_SECONDS)
            ) as conn:
                columns = {
                    str(col[1])
                    for col in conn.execute("PRAGMA table_info(conversation_summaries)").fetchall()
                }
                if "conversation_id" not in columns:
                    return []
                workspace_col = "workspace_uris" if "workspace_uris" in columns else "''"
                time_col = "last_modified_time" if "last_modified_time" in columns else "''"
                where = "WHERE killed = 0" if "killed" in columns else ""
                order = (
                    "ORDER BY last_modified_time DESC" if "last_modified_time" in columns else ""
                )
                rows = conn.execute(
                    f"SELECT conversation_id, title, preview, {workspace_col}, {time_col} "
                    f"FROM conversation_summaries {where} {order} LIMIT ?",
                    (limit * 2,),
                ).fetchall()
            items: list[RecentConversation] = []
            for conv_id, raw_title, raw_preview, raw_uris, raw_time in rows:
                cid = str(conv_id or "").strip()
                title = normalize_title(str(raw_title or "")) or normalize_title(
                    str(raw_preview or "")
                )
                if not cid or not title:
                    continue
                items.append(
                    RecentConversation(
                        conversation_id=cid,
                        title=title,
                        cwd=_parse_workspace_cwd(raw_uris),
                        updated_at=_parse_timestamp(raw_time),
                    )
                )
                if len(items) >= limit:
                    break
            return items
        return []

    def read(self, conversation_id: str) -> ConversationMeta | None:
        if not conversation_id or self._app_data_dir is None:
            return None
        db_path = self._app_data_dir / _SUMMARIES_DB
        db_stamp = _stat_stamp(db_path)
        if db_stamp is None:
            return None
        wal_stamp = _stat_stamp(db_path.with_name(f"{db_path.name}-wal"))
        stamp = (db_path, db_stamp, wal_stamp, conversation_id)
        if stamp == self._cached_stamp:
            return self._cached_meta
        meta = self._query(db_path, conversation_id)
        self._cached_stamp = stamp
        self._cached_meta = meta
        return meta

    def _query(self, db_path: Path, conversation_id: str) -> ConversationMeta | None:
        uri = f"{db_path.resolve().as_uri()}?mode=ro"
        with contextlib.suppress(sqlite3.Error, OSError):
            with contextlib.closing(
                sqlite3.connect(uri, uri=True, timeout=_SQLITE_TIMEOUT_SECONDS)
            ) as conn:
                row = conn.execute(
                    "SELECT title, preview, status FROM conversation_summaries "
                    "WHERE conversation_id = ? LIMIT 1",
                    (conversation_id,),
                ).fetchone()
            if row is None:
                return None
            raw_title, raw_preview, raw_status = row
            title = normalize_title(str(raw_title or "")) or normalize_title(str(raw_preview or ""))
            activity: SessionActivity = (
                "busy" if str(raw_status or "") == _RUNNING_STATUS else "idle"
            )
            return ConversationMeta(title=title, activity=activity)
        return None
