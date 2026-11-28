"""Non-blocking advisory locks on an open file; the OS drops them when the holder dies.

[INPUT]
- agylib.osapi::IS_WINDOWS (POS: 系统适配层)
[OUTPUT]
- try_lock / unlock: 尝试加共享或独占锁、解锁
[POS] 跨进程文件锁。Windows 用 LockFileEx，macOS 用 flock。
"""

from __future__ import annotations

from typing import IO

from agylib.osapi import IS_WINDOWS


def try_lock(handle: IO[bytes], *, exclusive: bool) -> bool:
    """Lock `handle` without waiting; False when another holder conflicts."""
    if IS_WINDOWS:
        import msvcrt

        from agylib.osapi import _win32

        return _win32.lock_file(msvcrt.get_osfhandle(handle.fileno()), exclusive)
    import fcntl

    mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
    try:
        fcntl.flock(handle, mode | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def unlock(handle: IO[bytes]) -> None:
    if IS_WINDOWS:
        import msvcrt

        from agylib.osapi import _win32

        _win32.unlock_file(msvcrt.get_osfhandle(handle.fileno()))
        return
    import fcntl

    fcntl.flock(handle, fcntl.LOCK_UN)
