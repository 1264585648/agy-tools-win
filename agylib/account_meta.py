"""What the user notes about each account: tags and a free-text note.

Kept apart from the account list (which agy-auto and the hooks also read) in one small JSON
file, replaced atomically. An unreadable file reads as "no notes": notes never stop the app.

[INPUT]
- agylib.errors::UserFacingError (POS: 面向用户的错误)
- agylib.file_mutex::held (POS: 跨进程互斥)
- agylib.paths::ACCOUNT_META_FILE (POS: 文件路径常量)
[OUTPUT]
- AccountMeta / MetaError: 一个账号的标签与备注 / 输入不合法
- load_meta / set_meta / forget_meta / parse_meta_request: 读取、保存、删除与解析请求
[POS] 账号备注。账号的标签与备注，独立于账号名单保存。
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from agylib.errors import UserFacingError
from agylib.file_mutex import MutexTimeoutError, held
from agylib.paths import ACCOUNT_META_FILE

MAX_TAGS = 8
MAX_TAG_LENGTH = 24
MAX_NOTE_LENGTH = 200
MAX_COUNTRY_LENGTH = 32
_LOCK_TIMEOUT_SECONDS = 10.0


class MetaError(UserFacingError):
    """Tags or a note that cannot be saved as given."""


@dataclass(frozen=True)
class AccountMeta:
    tags: tuple[str, ...] = field(default_factory=tuple)
    note: str = ""
    country: str = ""

    def to_json(self) -> dict[str, object]:
        data: dict[str, object] = {"tags": list(self.tags), "note": self.note}
        if self.country:
            data["country"] = self.country
        return data

    @property
    def empty(self) -> bool:
        return not self.tags and not self.note and not self.country


def _clean_tags(tags: Iterable[object]) -> tuple[str, ...]:
    cleaned: list[str] = []
    for tag in tags:
        if not isinstance(tag, str):
            raise MetaError("标签必须是文字")
        text = " ".join(tag.split())
        if not text:
            continue
        if len(text) > MAX_TAG_LENGTH:
            raise MetaError(f"标签最长 {MAX_TAG_LENGTH} 个字")
        if text not in cleaned:
            cleaned.append(text)
    if len(cleaned) > MAX_TAGS:
        raise MetaError(f"每个账号最多 {MAX_TAGS} 个标签")
    return tuple(cleaned)


def _clean_note(note: object) -> str:
    if not isinstance(note, str):
        raise MetaError("备注必须是文字")
    text = note.strip()
    if len(text) > MAX_NOTE_LENGTH:
        raise MetaError(f"备注最长 {MAX_NOTE_LENGTH} 个字")
    return text


def _clean_country(country: object) -> str:
    if not isinstance(country, str):
        raise MetaError("所属地区必须是文字")
    text = " ".join(country.split())
    if len(text) > MAX_COUNTRY_LENGTH:
        raise MetaError(f"所属地区最长 {MAX_COUNTRY_LENGTH} 个字")
    return text.upper() if len(text) == 2 and text.isascii() and text.isalpha() else text


def _read(path: Path) -> dict[str, object]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def load_meta(path: Path = ACCOUNT_META_FILE) -> dict[str, AccountMeta]:
    """Every account's notes, by e-mail; entries that do not parse are skipped."""
    found: dict[str, AccountMeta] = {}
    for email, entry in _read(path).items():
        if not isinstance(entry, Mapping):
            continue
        try:
            meta = AccountMeta(
                _clean_tags(entry.get("tags") or []),
                _clean_note(entry.get("note") or ""),
                _clean_country(entry.get("country") or ""),
            )
        except MetaError:
            continue
        found[email] = meta
    return found


def _write(path: Path, entries: Mapping[str, AccountMeta]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {email: meta.to_json() for email, meta in sorted(entries.items()) if not meta.empty}
    handle, staged = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(json.dumps(body, ensure_ascii=False, indent=2))
        Path(staged).replace(path)
    except BaseException:
        Path(staged).unlink(missing_ok=True)
        raise


@contextmanager
def _editing(path: Path) -> Iterator[None]:
    """One writer at a time across processes: read-modify-write must not lose an update."""
    try:
        with held(path.with_name(f".{path.name}.lock"), _LOCK_TIMEOUT_SECONDS):
            yield
    except MutexTimeoutError as exc:
        raise MetaError("备注正在被另一个窗口修改，请稍后再试", str(exc)) from exc


def set_meta(
    email: str,
    tags: Iterable[object],
    note: object,
    path: Path = ACCOUNT_META_FILE,
    country: object = "",
) -> AccountMeta:
    meta = AccountMeta(_clean_tags(tags), _clean_note(note), _clean_country(country))
    with _editing(path):
        entries = load_meta(path)
        entries[email] = meta
        _write(path, entries)
    return meta


def forget_meta(emails: Iterable[str], path: Path = ACCOUNT_META_FILE) -> None:
    gone = set(emails)
    with _editing(path):
        entries = load_meta(path)
        remaining = {email: meta for email, meta in entries.items() if email not in gone}
        if len(remaining) != len(entries):
            _write(path, remaining)


def parse_meta_request(text: str) -> tuple[str, list[object], object, object]:
    """`{"email", "tags", "note", "country"?}` as the app sends it on stdin."""
    try:
        payload = json.loads(text)
    except ValueError as exc:
        raise MetaError("备注内容无法读取，请重试", str(exc)) from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("email"), str):
        raise MetaError("备注内容无法读取，请重试")
    tags = payload.get("tags") or []
    if not isinstance(tags, list):
        raise MetaError("标签必须是列表")
    return payload["email"], tags, payload.get("note") or "", payload.get("country") or ""
