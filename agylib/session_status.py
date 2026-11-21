"""A session's live status, kept in one small JSON file for the desktop app to watch.

[INPUT] 无项目内依赖
[OUTPUT]
- SessionStatus: 状态变化时原子写文件
[POS] 会话状态文件。把一个会话的实时状态写成小 JSON 文件，供桌面应用监视。
"""

from __future__ import annotations

import contextlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

SessionState = Literal["starting", "running", "switching", "exhausted", "failed"]
SessionMode = Literal["pinned", "auto"]


@dataclass
class SessionStatus:
    """Written atomically on every change; `message` is text meant for the user."""

    path: Path
    mode: SessionMode
    model: str
    account: str = ""
    state: SessionState = "starting"
    conversation_id: str = ""
    message: str = ""

    def set(
        self,
        state: SessionState,
        message: str = "",
        *,
        account: str | None = None,
        conversation_id: str | None = None,
    ) -> None:
        self.state = state
        self.message = message
        if account is not None:
            self.account = account
        if conversation_id is not None:
            self.conversation_id = conversation_id
        self._write()

    def _write(self) -> None:
        payload = {
            "mode": self.mode,
            "model": self.model,
            "account": self.account,
            "state": self.state,
            "conversation_id": self.conversation_id,
            "message": self.message,
            "updated_at": time.time(),
        }
        # A status that cannot be written must not take the session down with it.
        with contextlib.suppress(OSError):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            temp.replace(self.path)
