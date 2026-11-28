"""Terminal hygiene around agy child processes.

[INPUT]
- agylib.osapi.console::sane (POS: 终端复位)
[OUTPUT]
- sane: 复位终端
[POS] 终端复位。agy 子进程被杀或崩溃后复位终端模式（实现见 osapi.console）。
"""

from __future__ import annotations

from agylib.osapi.console import sane

__all__ = ["sane"]
