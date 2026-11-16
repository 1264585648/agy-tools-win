"""Record of automatic-switch decisions, plus a desktop alert for those needing the user.

The agy TUI owns the screen while it runs, so the terminal cannot carry a message
mid-session; the journal file and a macOS notification are the channels that still
work then.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from agylib.paths import JOURNAL_FILE

Notifier = Callable[[str], None]

_NOTIFY_TIMEOUT_SECONDS = 10
_NOTIFY_SCRIPT = (
    "on run argv",
    'display notification (item 1 of argv) with title "agy-auto"',
    "end run",
)


def desktop_notification(message: str) -> None:
    """Best effort: a missing osascript or a denied permission must never break a session."""
    command = ["osascript"]
    for line in _NOTIFY_SCRIPT:
        command += ["-e", line]
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(
            [*command, message],
            capture_output=True,
            timeout=_NOTIFY_TIMEOUT_SECONDS,
            check=False,
        )


class Journal:
    def __init__(
        self, path: Path = JOURNAL_FILE, notifier: Notifier = desktop_notification
    ) -> None:
        self._path = path
        self._notifier = notifier

    def record(self, message: str) -> None:
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        line = f"{stamp} [pid {os.getpid()}] {message}\n"
        # A journal that cannot be written must not take the session down with it.
        with contextlib.suppress(OSError):
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(line)

    def alert(self, message: str) -> None:
        self.record(message)
        self._notifier(message)
