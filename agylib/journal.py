"""Record of automatic-switch decisions, plus a desktop alert for those needing the user.

[INPUT]
- agylib.errors::with_detail (POS: 面向用户的错误)
- agylib.paths::JOURNAL_FILE (POS: 文件路径常量)
[OUTPUT]
- Journal: 追加日志并按需通知
- desktop_notification: 发桌面通知
[POS] 切换日志与提醒。记录自动切换的决定，需要用户处理时发桌面通知；两者都不能拖垮会话。
"""

from __future__ import annotations

import contextlib
import os
import time
from collections.abc import Callable
from pathlib import Path

from agylib.errors import with_detail
from agylib.osapi.notify import desktop_notification
from agylib.paths import JOURNAL_FILE

Notifier = Callable[[str], None]

DEFAULT_TITLE = "agy-auto"


class Journal:
    def __init__(
        self, path: Path = JOURNAL_FILE, notifier: Notifier = desktop_notification
    ) -> None:
        self._path = path
        self._notifier = notifier

    def record(self, message: str) -> None:
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        line = f"{stamp} [pid {os.getpid()}] {message}\n"
        with contextlib.suppress(OSError):
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(line)

    def alert(self, message: str, detail: str = "") -> None:
        """Notify the user of `message`; the journal also keeps the technical `detail`."""
        self.record(with_detail(message, detail))
        self._notifier(message)
