"""Putting the terminal back after a killed or crashed agy left it in raw mode.

[INPUT]
- agylib.osapi::IS_WINDOWS (POS: 系统适配层)
[OUTPUT]
- sane: 复位终端/控制台模式
[POS] 终端复位。Windows 复位控制台模式，macOS 执行 stty sane。
"""

from __future__ import annotations

import contextlib
import subprocess

from agylib.osapi import IS_WINDOWS


def sane() -> None:
    """Best effort; never raises."""
    if IS_WINDOWS:
        with contextlib.suppress(OSError, AttributeError):
            from agylib.osapi import _win32

            _win32.reset_console()
        return
    with contextlib.suppress(OSError):
        subprocess.run(["stty", "sane"], stderr=subprocess.DEVNULL, check=False)
