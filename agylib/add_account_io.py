"""The agy child of a sign-in attempt and the app's command stream, as one event queue.

Both sources are read on threads, so the attempt loop works the same on every OS:
`select()` cannot wait on pipes or a console on Windows. agy runs on a pseudo-terminal
on macOS (it prints the sign-in prompt only to a terminal) and on plain pipes on Windows,
where the sign-in URL is also caught by the browser stand-in.

[INPUT]
- agylib.osapi::IS_WINDOWS (POS: 系统适配层)
- agylib.osapi.procs::isolated_popen_kwargs, kill_tree (POS: 进程适配)
[OUTPUT]
- Event: ("output", bytes) | ("closed", None) | ("command", dict)
- CommandReader: 读取应用发来的 JSON 命令行
- AgyConsole / spawn_console: 启动登录用的 agy 子进程、读其输出、写入授权码，结束时清理进程树
[POS] 添加账号的输入输出。把 agy 输出与应用命令汇成一个事件队列。
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Literal

from agylib.osapi import IS_WINDOWS
from agylib.osapi.procs import isolated_popen_kwargs, kill_tree

EventKind = Literal["output", "closed", "command"]
Event = tuple[EventKind, object]

_CHUNK = 4096
_STOP_GRACE_SECONDS = 3.0


class CommandReader(threading.Thread):
    """JSON commands, one per line, from `fd`; end of input means the app is gone (cancel)."""

    def __init__(self, fd: int, events: queue.Queue[Event]) -> None:
        super().__init__(name="add-account-commands", daemon=True)
        self._fd = fd
        self._events = events

    def run(self) -> None:
        pending = b""
        while True:
            try:
                chunk = os.read(self._fd, _CHUNK)
            except OSError:
                chunk = b""
            if not chunk:
                self._events.put(("command", {"cmd": "cancel"}))
                return
            *lines, pending = (pending + chunk).split(b"\n")
            for line in lines:
                with contextlib.suppress(ValueError):
                    parsed: object = json.loads(line)
                    if isinstance(parsed, dict):
                        self._events.put(("command", parsed))


def _pump(read: Callable[[], bytes], events: queue.Queue[Event]) -> None:
    while True:
        try:
            chunk = read()
        except OSError:
            chunk = b""
        if not chunk:
            events.put(("closed", None))
            return
        events.put(("output", chunk))


class AgyConsole:
    """A running agy: its combined output feeds the queue; `write` types into it."""

    def __init__(self, pid: int, write: Callable[[bytes], None], stop: Callable[[], None]) -> None:
        self.pid = pid
        self._write = write
        self._stop = stop

    def write(self, data: bytes) -> None:
        with contextlib.suppress(OSError, ValueError):
            self._write(data)

    def stop(self) -> None:
        self._stop()


@contextlib.contextmanager
def _spawn_pipes(
    argv: Sequence[str], env: Mapping[str, str], events: queue.Queue[Event]
) -> Iterator[AgyConsole]:
    proc = subprocess.Popen(
        list(argv),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=dict(env),
        **isolated_popen_kwargs(),  # type: ignore[arg-type]
    )
    assert proc.stdin is not None and proc.stdout is not None
    stdout, stdin = proc.stdout, proc.stdin

    def write(data: bytes) -> None:
        stdin.write(data)
        stdin.flush()

    def stop() -> None:
        if proc.poll() is None:
            kill_tree(proc.pid)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=_STOP_GRACE_SECONDS)

    threading.Thread(target=_pump, args=(lambda: stdout.read1(_CHUNK), events), daemon=True).start()
    console = AgyConsole(proc.pid, write, stop)
    try:
        yield console
    finally:
        console.stop()
        for stream in (stdin, stdout):
            with contextlib.suppress(OSError):
                stream.close()


@contextlib.contextmanager
def _spawn_pty(
    argv: Sequence[str], env: Mapping[str, str], events: queue.Queue[Event]
) -> Iterator[AgyConsole]:  # pragma: no cover - POSIX only
    import pty

    pid, master = pty.fork()
    if pid == 0:
        try:
            os.execve(argv[0], list(argv), dict(env))
        finally:
            os._exit(127)

    def reaped() -> bool:
        try:
            done, _status = os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            return True
        return done == pid

    def stop() -> None:
        # End agy's whole process group, whatever it left behind: politely, then for good.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(pid, signal.SIGTERM)
        deadline = time.monotonic() + _STOP_GRACE_SECONDS
        while not reaped() and time.monotonic() < deadline:
            time.sleep(0.05)
        kill_tree(pid)
        with contextlib.suppress(ChildProcessError):
            os.waitpid(pid, 0)

    threading.Thread(
        target=_pump, args=(lambda: os.read(master, _CHUNK), events), daemon=True
    ).start()
    console = AgyConsole(pid, lambda data: os.write(master, data) and None, stop)
    try:
        yield console
    finally:
        console.stop()
        with contextlib.suppress(OSError):
            os.close(master)


def spawn_console(
    argv: Sequence[str], env: Mapping[str, str], events: queue.Queue[Event]
) -> contextlib.AbstractContextManager[AgyConsole]:
    """Start agy for a sign-in; leaving the context ends it and everything it started."""
    return _spawn_pipes(argv, env, events) if IS_WINDOWS else _spawn_pty(argv, env, events)
