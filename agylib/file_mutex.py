"""A cross-process mutex on a lock file, waited for with a deadline.

Used where two copies of agy-core (the main window, the tray window, a scheduled check) could
otherwise do the same thing at once: switching a client, rewriting the account notes.

[INPUT]
- agylib.osapi.filelock::try_lock, unlock (POS: 跨进程文件锁)
[OUTPUT]
- held: 持有锁的上下文管理器，超时抛 MutexTimeoutError
- MutexTimeoutError: 等锁超时
[POS] 跨进程互斥。基于锁文件的独占锁，带超时等待。
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from agylib.osapi.filelock import try_lock, unlock

_POLL_SECONDS = 0.1


class MutexTimeoutError(TimeoutError):
    """Someone else held the lock for longer than we were willing to wait."""


@contextmanager
def held(path: Path, timeout: float) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        deadline = time.monotonic() + timeout
        while not try_lock(handle, exclusive=True):
            if time.monotonic() >= deadline:
                raise MutexTimeoutError(str(path))
            time.sleep(_POLL_SECONDS)
        try:
            yield
        finally:
            unlock(handle)
