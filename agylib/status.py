"""`agy-auto --status`: which of the running agy sessions automatic switching covers.

Only a session started through agy-auto is covered. One started directly (`agy` rather
than `agy-auto`) is plain agy, and nothing in it shows that; this lists the difference.

[INPUT]
- agylib.accounts::load_rotation_pool, RotationPool (POS: 凭据槽位与账号仓库)
- agylib.hooks (POS: agy 钩子配置)
- agylib.osapi.procs::ProcInfo, is_program, table (POS: 进程适配)
[OUTPUT]
- run / find_sessions / render: 列出会话并标明是否受监管
[POS] 监管状态查看。agy-auto --status：区分进程表里受监管与未受监管的 agy 会话。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from agylib import hooks
from agylib.accounts import RotationPool, load_rotation_pool
from agylib.osapi import procs
from agylib.osapi.procs import ProcInfo

# The supervisor is a Python script: its name is the script's, right after the interpreter.
_SUPERVISOR_ARGV_WINDOW = 3
_REOPEN_HINT = (
    "未监管的会话需要重新打开: 退出后用 agy-auto 启动，"
    "原会话用 agy-auto --conversation=<会话 ID> 续接。"
)


@dataclass(frozen=True)
class Session:
    pid: int
    supervisor: int | None  # pid of the agy-auto that started it


def find_sessions(processes: Mapping[int, ProcInfo]) -> list[Session]:
    """The agy processes a user sits in front of, each with the agy-auto above it, if any."""
    sessions: list[Session] = []
    for process in sorted(processes.values(), key=lambda p: p.pid):
        # The background updater and other helpers run without a terminal.
        if (
            not process.argv
            or not procs.is_program(process.argv[0], "agy")
            or not process.interactive
            or "--bg-updater" in process.argv
        ):
            continue
        parent = processes.get(process.ppid)
        supervised = parent is not None and any(
            procs.is_program(token, "agy-auto") for token in parent.argv[:_SUPERVISOR_ARGV_WINDOW]
        )
        sessions.append(Session(process.pid, parent.pid if parent and supervised else None))
    return sessions


def render(sessions: Sequence[Session], pool: RotationPool, hook_problem: str | None) -> str:
    manual = f"，手动账号 {len(pool.manual_only)} 个不参与" if pool.manual_only else ""
    short = "" if len(pool.accounts) >= 2 else "（不足 2 个，自动切换不会启用）"
    lines = [
        f"自动轮换账号池: {len(pool.accounts)} 个{short}{manual}",
        f"钩子: {hook_problem or '正常'}",
    ]
    if not sessions:
        lines.append("没有正在运行的 agy 会话")
        return "\n".join(lines)
    uncovered = [session for session in sessions if session.supervisor is None]
    lines.append(f"正在运行的 agy 会话 {len(sessions)} 个，其中 {len(uncovered)} 个未受监管:")
    for session in sessions:
        state = (
            "✗ 未监管，额度用尽时不会自动切换"
            if session.supervisor is None
            else f"✓ 受 agy-auto (pid {session.supervisor}) 监管"
        )
        lines.append(f"  pid {session.pid}  {state}")
    if uncovered:
        lines.append(_REOPEN_HINT)
    return "\n".join(lines)


def run() -> int:
    sessions = find_sessions(procs.table(details=True))
    print(render(sessions, load_rotation_pool(), hooks.problem()))
    return 0
