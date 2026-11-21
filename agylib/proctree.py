"""Process-tree helpers: stopping agy must not leave its helper processes behind.

agy shuts down the MCP servers it has connected to, but one that is still starting (an
`npx` server can take seconds) is orphaned when agy exits, as is everything under an agy
that had to be killed. The supervisor therefore records agy's descendants before stopping
it and reaps whichever outlive it.

[INPUT] 无项目内依赖
[OUTPUT]
- descendants / reap: 列出并回收后代进程
[POS] 进程树工具。取进程的后代并回收，确保停止 agy 不留下它的辅助进程。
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
