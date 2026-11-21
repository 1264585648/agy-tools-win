"""Terminal hygiene around agy child processes.

[INPUT] 无项目内依赖
[OUTPUT]
- sane: 复位终端
[POS] 终端复位。agy 子进程被杀或崩溃后复位 tty 模式。
"""

from __future__ import annotations

import contextlib
import subprocess


def sane() -> None:
    """Reset tty modes; a killed or crashed agy can leave the terminal in raw mode."""
    with contextlib.suppress(OSError):
        subprocess.run(["stty", "sane"], stderr=subprocess.DEVNULL, check=False)
