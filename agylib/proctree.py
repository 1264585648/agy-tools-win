"""Process-tree helpers: stopping agy must not leave its helper processes behind.

agy shuts down the MCP servers it has connected to, but one that is still starting (an
`npx` server can take seconds) is orphaned when agy exits, as is everything under an agy
that had to be killed. The supervisor therefore records agy's descendants before stopping
it and reaps whichever outlive it.

[INPUT] 无项目内依赖
[OUTPUT]
- descendants / detached_children / live_pids / reap: 列出、检测独立进程组并回收后代进程
[POS] 进程树工具。取进程的后代并回收，确保停止 agy 不留辅助进程，并识别后台脚本子进程。
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import time
from collections import defaultdict
from collections.abc import Iterable

_POLL_SECONDS = 0.05


def descendants(root: int) -> list[int]:
    """Live descendants of `root`, deepest first (a parent is never listed before its child)."""
    try:
        table = subprocess.run(
            ["ps", "-axo", "pid=,ppid="], capture_output=True, text=True, check=False
        ).stdout
    except OSError:
        return []
    children: dict[int, list[int]] = defaultdict(list)
    for line in table.splitlines():
        fields = line.split()
        if len(fields) == 2 and all(field.isdigit() for field in fields):
            children[int(fields[1])].append(int(fields[0]))
    found: list[int] = []
    frontier = [root]
    while frontier:
        frontier = [child for parent in frontier for child in children.get(parent, [])]
        found.extend(frontier)
    return found[::-1]


def _live_ps_rows() -> list[tuple[int, int, int]]:
    """Return `(pid, ppid, pgid)` rows for live non-zombie processes from `ps`."""
    try:
        table = subprocess.run(
            ["ps", "-axo", "pid=,ppid=,pgid=,stat="],
            capture_output=True,
            text=True,
            check=False,
            timeout=1.0,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    rows: list[tuple[int, int, int]] = []
    for line in table.splitlines():
        fields = line.split()
        if len(fields) < 4 or not all(field.isdigit() for field in fields[:3]):
            continue
        if not fields[3].startswith("Z"):
            rows.append((int(fields[0]), int(fields[1]), int(fields[2])))
    return rows


def detached_children(parent: int) -> set[int]:
    """Live non-zombie direct children of `parent` running in their own process group."""
    try:
        parent_pgid = os.getpgid(parent)
    except OSError:
        return set()
    return {
        pid
        for pid, ppid, pgid in _live_ps_rows()
        if ppid == parent and pgid != parent_pgid
    }


def live_pids(pids: Iterable[int]) -> set[int]:
    """Subset of `pids` that still exist and are not zombies (`Z`)."""
    wanted = {pid for pid in pids if pid > 0}
    if not wanted:
        return set()
    return {pid for pid, _, _ in _live_ps_rows() if pid in wanted}


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _signal(pid: int, signum: signal.Signals) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.kill(pid, signum)


def reap(pids: Iterable[int], grace_seconds: float) -> None:
    """Stop the processes still alive: SIGTERM, then SIGKILL for those past the grace period."""
    alive = [pid for pid in pids if _alive(pid)]
    for pid in alive:
        _signal(pid, signal.SIGTERM)
    deadline = time.monotonic() + grace_seconds
    while alive and time.monotonic() < deadline:
        time.sleep(_POLL_SECONDS)
        alive = [pid for pid in alive if _alive(pid)]
    for pid in alive:
        _signal(pid, signal.SIGKILL)
