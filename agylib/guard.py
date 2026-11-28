"""The guard: a one-time warning in an agy session that no agy-auto supervises.

A plain `agy` (a terminal tab opened before the alias existed, another shell, a launcher)
never reaches the supervisor, so its quota error ends the turn instead of switching
accounts, and nothing on screen says it would. agy runs this as a PreInvocation hook
before every model call; for such a session the first call carries one error row in the
TUI that names the command reopening the conversation under supervision. The model never
sees that row, and the model call itself goes ahead.

Sessions that are supervised, or that agy-auto deliberately left alone, are answered by
the `agy-auto-guard` shell script before Python starts; print mode and subcommands are
skipped here, since an error row would fail a script's `agy -p`.

[INPUT]
- agylib.argv::should_supervise (POS: 命令行参数判定)
- agylib.journal::Journal (POS: 切换日志与提醒)
- agylib.paths::GUARD_DIR (POS: 文件路径常量)
[OUTPUT]
- run: guard 钩子入口
- respond: 对一次 PreInvocation 事件，每个 agy 只提示一次，其余回答 {}
- warning_text / find_agy: 生成提示文案；找到运行钩子的 agy 进程
[POS] 未监管会话提示。为没有 agy-auto 监管的 agy 会话做一次性警告，且绝不拖慢 agy。
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from agylib.argv import should_supervise
from agylib.journal import Journal
from agylib.osapi import procs
from agylib.osapi.procs import ProcInfo
from agylib.paths import GUARD_DIR

# hook command -> shell -> agy: a few hops reach agy; a chain without one is not an agy session.
_MAX_HOPS = 8
# A marker only has to outlive its agy; the start time in its name keeps a reused pid apart.
_MARKER_MAX_AGE_SECONDS = 14 * 24 * 3600
_NO_REPLY = "{}"


@dataclass(frozen=True)
class AgyProcess:
    pid: int
    started: str
    interactive: bool
    args: tuple[str, ...]


def find_agy(
    start_pid: int, lookup: Callable[[int], ProcInfo | None] = procs.info
) -> AgyProcess | None:
    """The agy process that ran the hook: the nearest ancestor of `start_pid` named agy."""
    pid = start_pid
    for _ in range(_MAX_HOPS):
        row = lookup(pid)
        if row is None or not row.argv:
            return None
        if procs.is_program(row.argv[0], "agy"):
            return AgyProcess(pid, row.started, row.interactive, row.argv[1:])
        if row.ppid <= 1:
            return None
        pid = row.ppid
    return None


def _prune(directory: Path) -> None:
    cutoff = time.time() - _MARKER_MAX_AGE_SECONDS
    for marker in directory.iterdir():
        with contextlib.suppress(OSError):
            if marker.stat().st_mtime < cutoff:
                marker.unlink()


def _claim_warning(agy: AgyProcess, directory: Path) -> bool:
    """True for the first call from this agy process, False once it has been warned.

    The marker is created exclusively, so two calls racing for it cannot both win.
    """
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    _prune(directory)
    started = "".join(char if char.isalnum() else "_" for char in agy.started)
    try:
        with (directory / f"{agy.pid}-{started}").open("x"):
            return True
    except FileExistsError:
        return False


def _conversation_id(raw_payload: str) -> str:
    try:
        payload: object = json.loads(raw_payload)
    except ValueError:
        return ""
    value = payload.get("conversationId") if isinstance(payload, dict) else None
    return value if isinstance(value, str) else ""


def warning_text(conversation_id: str) -> str:
    resume = f"`agy --conversation={conversation_id}`" if conversation_id else "`agy`"
    # agy keeps the row in the conversation and shows it again whenever it is reopened, so
    # it describes that launch rather than "this session", which would be wrong by then.
    return (
        "[agy-auto] 这次启动的 agy 未受监管：账号额度用尽时不会自动切换账号。"
        f"请退出后在新开的终端标签页里用 {resume} 续接；"
        "`agy-auto --status` 可查看哪些会话未被覆盖。"
    )


def respond(raw_payload: str, agy: AgyProcess | None, directory: Path, journal: Journal) -> str:
    """The hook's stdout for one PreInvocation event: the warning once per agy, else `{}`."""
    if agy is None or not should_supervise(agy.args, agy.interactive):
        return _NO_REPLY
    if not _claim_warning(agy, directory):
        return _NO_REPLY
    journal.record(f"agy 会话 pid {agy.pid} 未受监管，已在界面提示")
    step = {"errorMessage": {"userMessage": warning_text(_conversation_id(raw_payload))}}
    return json.dumps({"injectSteps": [step]})


def run() -> int:
    """Entry of `agy-auto --guard`: answer the hook; never fails, so agy is never held up."""
    journal = Journal()
    try:
        reply = respond(sys.stdin.read(), find_agy(os.getppid()), GUARD_DIR, journal)
    except Exception as exc:
        reply = _NO_REPLY
        journal.record(f"未监管提示出错，已放行: {exc!r}")
    print(reply)
    return 0
