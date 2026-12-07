"""Process table, liveness, killing, and child-process launch flavours.

[INPUT]
- agylib.osapi::IS_WINDOWS (POS: 系统适配层)
[OUTPUT]
- ProcInfo / table / info: 进程表（pid、父 pid、进程组、是否有终端、启动时间、命令行）
- alive / kill / kill_tree: 存活检测与结束进程
- exe_name / is_program: 取程序文件名；判断命令行首项是否为某程序（忽略目录与 .exe/.cmd/.py 后缀）
- command_for: 运行某程序的 argv（.py 由当前解释器执行）
- hidden_window_kwargs: 不弹控制台窗口的 Popen 参数
- isolated_popen_kwargs: 让子进程脱离当前终端信号的 Popen 参数
- run_replacing: 用子程序替换当前进程（Windows 上等价为运行并以其退出码退出）
- TERMINATION_SIGNALS: 当前系统可用的终止信号
[POS] 进程适配。Windows 用 Toolhelp/NtQueryInformationProcess，macOS 用 ps。
"""

from __future__ import annotations

import contextlib
import os
import shlex
import signal
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePath
from typing import NoReturn

from agylib.osapi import IS_WINDOWS

TERMINATION_SIGNALS: tuple[signal.Signals, ...] = tuple(
    sig
    for name in ("SIGTERM", "SIGHUP", "SIGBREAK")
    if (sig := getattr(signal, name, None)) is not None
)

_PS_TIMEOUT_SECONDS = 5.0
_START_TIME_FIELDS = 5  # `ps -o lstart` prints "Tue Nov 17 16:21:48 2026"
_NO_TERMINAL = "??"
_PROGRAM_SUFFIXES = (".exe", ".cmd", ".bat", ".py")


@dataclass(frozen=True)
class ProcInfo:
    pid: int
    ppid: int
    pgid: int | None  # None on Windows, which has no process groups
    interactive: bool  # attached to a terminal (always True on Windows)
    started: str  # opaque; equal values mean the same process instance
    argv: tuple[str, ...]
    zombie: bool = False


def exe_name(token: str) -> str:
    """Lower-cased file name of `token` (an argv[0]), either slash style."""
    return PurePath(token.replace("\\", "/")).name.lower()


def is_program(token: str, name: str) -> bool:
    """Whether `token` (an argv[0]) names program `name`, wherever it is installed."""
    base = exe_name(token)
    for suffix in _PROGRAM_SUFFIXES:
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    return base == name.lower()


# ------------------------------------------------------------------ table


def _split_windows_cmdline(line: str) -> tuple[str, ...]:
    if not line:
        return ()
    import ctypes
    from ctypes import wintypes

    shell32 = ctypes.WinDLL("shell32")
    kernel32 = ctypes.WinDLL("kernel32")
    shell32.CommandLineToArgvW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    count = ctypes.c_int(0)
    argv = shell32.CommandLineToArgvW(line, ctypes.byref(count))
    if not argv:
        return tuple(line.split())
    try:
        return tuple(argv[i] for i in range(count.value))
    finally:
        kernel32.LocalFree(argv)


def _windows_info(pid: int, ppid: int, exe: str, details: bool) -> ProcInfo:
    from agylib.osapi import _win32

    argv: tuple[str, ...] = (exe,)
    started = ""
    if details:
        line = _win32.process_command_line(pid)
        if line:
            argv = _split_windows_cmdline(line) or argv
        created = _win32.process_start_time(pid)
        started = str(created) if created is not None else ""
    return ProcInfo(pid, ppid, None, True, started, argv)


def _posix_rows(pids: Sequence[int] | None) -> dict[int, ProcInfo]:
    cmd = ["ps", "-o", "pid=,ppid=,pgid=,stat=,tty=,lstart=,command="]
    cmd += ["-p", ",".join(map(str, pids))] if pids else ["-ax"]
    try:
        listing = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=_PS_TIMEOUT_SECONDS,
            check=False,
            env={**os.environ, "LC_ALL": "C"},  # lstart's layout depends on the locale
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    return parse_ps(listing)


def parse_ps(listing: str) -> dict[int, ProcInfo]:
    """Rows of `ps -o pid=,ppid=,pgid=,stat=,tty=,lstart=,command=`; malformed rows skipped."""
    rows: dict[int, ProcInfo] = {}
    command_at = 5 + _START_TIME_FIELDS
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) <= command_at or not all(f.isdigit() for f in fields[:3]):
            continue
        pid, ppid, pgid = (int(f) for f in fields[:3])
        rows[pid] = ProcInfo(
            pid,
            ppid,
            pgid,
            fields[4] != _NO_TERMINAL,
            " ".join(fields[5:command_at]),
            tuple(fields[command_at:]),
            zombie=fields[3].startswith("Z"),
        )
    return rows


def table(
    *, details: bool = False, name_filter: Callable[[str], bool] | None = None
) -> dict[int, ProcInfo]:
    """Every live process by pid. `details` adds argv and start time on Windows (slower).

    When `name_filter` is given on Windows, expensive command-line reads (`ReadProcessMemory`)
    are skipped for processes whose executable name does not match.
    """
    if not IS_WINDOWS:
        return {pid: row for pid, row in _posix_rows(None).items() if not row.zombie}
    from agylib.osapi import _win32

    rows: dict[int, ProcInfo] = {}
    for row in _win32.process_snapshot():
        if row.pid == 0 or row.pid == row.ppid:
            continue
        want_details = details and (name_filter is None or name_filter(row.exe))
        rows[row.pid] = _windows_info(row.pid, row.ppid, row.exe, want_details)
    return rows


def info(pid: int) -> ProcInfo | None:
    """Full details of one process; None when it is gone or unreadable."""
    if not IS_WINDOWS:
        return _posix_rows([pid]).get(pid)
    from agylib.osapi import _win32

    for row in _win32.process_snapshot():
        if row.pid == pid:
            return _windows_info(row.pid, row.ppid, row.exe, True)
    return None


# ------------------------------------------------------------------ liveness & killing


def alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if IS_WINDOWS:
        from agylib.osapi import _win32

        return _win32.process_alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def kill(pid: int, *, force: bool) -> None:
    """Ask `pid` to stop (SIGTERM) or end it (SIGKILL / TerminateProcess). Gone is fine."""
    if IS_WINDOWS:
        from agylib.osapi import _win32

        # Windows offers no polite stop for a process outside our console group.
        _win32.terminate_process(pid)
        return
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)


def kill_tree(root: int) -> None:
    """End `root` and everything below it, at once."""
    if not IS_WINDOWS:
        # Children launched with isolated_popen_kwargs() lead their own process group.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(root, signal.SIGKILL)
        return
    children: dict[int, list[int]] = {}
    for proc in table().values():
        children.setdefault(proc.ppid, []).append(proc.pid)
    order, frontier = [root], [root]
    while frontier:
        frontier = [c for p in frontier for c in children.get(p, []) if c not in order]
        order.extend(frontier)
    for pid in reversed(order):
        kill(pid, force=True)


# ------------------------------------------------------------------ launching


def command_for(program: str | os.PathLike[str], args: Sequence[str]) -> list[str]:
    """argv that runs `program`: a Python script goes through this interpreter, which a
    `.py` stand-in for agy (tests, diagnostics) needs on Windows."""
    text = os.fspath(program)
    if text.lower().endswith(".py"):
        return [sys.executable, text, *args]
    return [text, *args]


def hidden_window_kwargs() -> dict[str, object]:
    """Popen options that stop a console program from flashing a window on Windows."""
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}


def isolated_popen_kwargs() -> dict[str, object]:
    """Popen options that keep a terminal's Ctrl-C away from the child and hide any window."""
    if IS_WINDOWS:
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        return {"creationflags": flags}
    return {"start_new_session": True}


def run_replacing(argv: Sequence[str], env: Mapping[str, str]) -> NoReturn:
    """Become `argv`: exec on POSIX; on Windows run it in this console and exit with its code.

    Raises OSError when the program cannot be started.
    """
    if not IS_WINDOWS:
        os.execve(argv[0], list(argv), dict(env))
    # The child shares the console: Ctrl-C belongs to it, not to this waiting wrapper.
    previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        code = subprocess.call(list(argv), env=dict(env))
    finally:
        signal.signal(signal.SIGINT, previous)
    sys.exit(code)


def describe(argv: Sequence[str]) -> str:
    """A command line for messages."""
    return subprocess.list2cmdline(argv) if IS_WINDOWS else shlex.join(argv)
