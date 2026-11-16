"""Terminal hygiene around agy child processes."""

from __future__ import annotations

import contextlib
import subprocess


def sane() -> None:
    """Reset tty modes; a killed or crashed agy can leave the terminal in raw mode."""
    with contextlib.suppress(OSError):
        subprocess.run(["stty", "sane"], stderr=subprocess.DEVNULL, check=False)
