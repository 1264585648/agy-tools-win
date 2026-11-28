"""Process-tree helpers: stopping agy must not leave its helper processes behind.

[INPUT]
- agylib.osapi.procs (POS: 进程适配)
[OUTPUT]
- descendants / detached_children / live_pids / reap: 列出、检测独立进程组并回收后代进程
[POS] 进程树工具。取进程的后代并回收，确保停止 agy 不留辅助进程，并识别后台脚本子进程。
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Iterable, Mapping

from agylib.osapi import procs

_POLL_SECONDS = 0.05
# Console hosts belong to every console program on Windows; they are never agy's work.
_IGNORED_CHILDREN = frozenset({"conhost.exe", "openconsole.exe"})


def tree_below(root: int, table: Mapping[int, procs.ProcInfo]) -> list[int]:
    """Descendants of `root` in `table`, deepest first (a parent never precedes its child)."""
    children: dict[int, list[int]] = defaultdict(list)
    for proc in table.values():
        children[proc.ppid].append(proc.pid)
    found: list[int] = []
    frontier = [root]
    seen = {root}
    while frontier:
        frontier = [c for p in frontier for c in children.get(p, []) if c not in seen]
        seen.update(frontier)
        found.extend(frontier)
    return found[::-1]


def descendants(root: int) -> list[int]:
    """Live descendants of `root`, deepest first."""
    return tree_below(root, procs.table())


def detached_from(parent: int, table: Mapping[int, procs.ProcInfo]) -> set[int]:
    """Direct children of `parent` that run apart from it.

    POSIX: in their own process group (background scripts), which leaves out MCP servers
    sharing agy's group. Windows has no process groups, so every real child counts.
    """
    me = table.get(parent)
    return {
        proc.pid
        for proc in table.values()
        if proc.ppid == parent
        and proc.pid != parent
        and (proc.pgid is None or me is None or proc.pgid != me.pgid)
        and procs.exe_name(proc.argv[0]) not in _IGNORED_CHILDREN
    }


def detached_children(parent: int) -> set[int]:
    return detached_from(parent, procs.table())


def live_pids(pids: Iterable[int]) -> set[int]:
    """Subset of `pids` that still run."""
    wanted = {pid for pid in pids if pid > 0}
    if not wanted:
        return set()
    return {pid for pid in procs.table() if pid in wanted}


def reap(pids: Iterable[int], grace_seconds: float) -> None:
    """Stop the processes still alive: ask first, then force those past the grace period."""
    alive = [pid for pid in pids if procs.alive(pid)]
    if not alive:
        return
    for pid in alive:
        procs.kill(pid, force=False)
    deadline = time.monotonic() + grace_seconds
    while alive and time.monotonic() < deadline:
        time.sleep(_POLL_SECONDS)
        alive = [pid for pid in alive if procs.alive(pid)]
    for pid in alive:
        procs.kill(pid, force=True)
