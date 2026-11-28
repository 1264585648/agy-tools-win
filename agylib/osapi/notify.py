"""Desktop notifications; best effort, a failure must never break a session.

[INPUT]
- agylib.osapi::IS_WINDOWS (POS: 系统适配层)
[OUTPUT]
- desktop_notification: 发一条桌面通知
[POS] 桌面通知。Windows 用 PowerShell 弹 Toast，macOS 用 osascript。
"""

from __future__ import annotations

import contextlib
import os
import subprocess

from agylib.osapi import IS_WINDOWS

_TIMEOUT_SECONDS = 10
# Text travels through environment variables, never through the script, so nothing in a
# message can be interpreted by PowerShell.
_TOAST_SCRIPT = (
    "$ErrorActionPreference='Stop';"
    "[void][Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,"
    "ContentType=WindowsRuntime];"
    "$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
    "[Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
    "$n=$t.GetElementsByTagName('text');"
    "[void]$n.Item(0).AppendChild($t.CreateTextNode($env:AGY_NOTIFY_TITLE));"
    "[void]$n.Item(1).AppendChild($t.CreateTextNode($env:AGY_NOTIFY_MSG));"
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
    "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe')"
    ".Show([Windows.UI.Notifications.ToastNotification]::new($t))"
)
_MAC_SCRIPT = (
    "on run argv",
    "display notification (item 1 of argv) with title (item 2 of argv)",
    "end run",
)


def _command(message: str, title: str) -> tuple[list[str], dict[str, str] | None, int]:
    if IS_WINDOWS:
        env = {**os.environ, "AGY_NOTIFY_TITLE": title, "AGY_NOTIFY_MSG": message}
        cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", _TOAST_SCRIPT]
        return cmd, env, subprocess.CREATE_NO_WINDOW
    cmd = ["osascript"]
    for line in _MAC_SCRIPT:
        cmd += ["-e", line]
    return [*cmd, message, title], None, 0


def desktop_notification(message: str, title: str = "agy-auto") -> None:
    cmd, env, flags = _command(message, title)
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(
            cmd,
            env=env,
            capture_output=True,
            timeout=_TIMEOUT_SECONDS,
            check=False,
            creationflags=flags,
        )
