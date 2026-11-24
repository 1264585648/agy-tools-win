"""Parsing and classification of the Stop events agy's hook delivers.

[INPUT] 无项目内依赖
[OUTPUT]
- parse_event / classify: 解析并分类事件
- StopEvent / Verdict: 事件与判定结果
- EventTail: 增量读取事件文件
- reset_hint: 从错误信息里取出「Resets in …」的剩余时间文字
[POS] Stop 事件解析。解析 agy 钩子送来的 Stop 事件并判定是否额度耗尽，按行增量读取事件文件。
"""

from __future__ import annotations

import enum
import json
import re
from dataclasses import dataclass
from pathlib import Path

# The only per-account quota failure seen in agy's logs; anything else that merely
# mentions quota is reported as SUSPECT so message drift is noticed, never acted on.
_QUOTA = re.compile(r"RESOURCE_EXHAUSTED \(code 429\):\s*Individual quota reached", re.IGNORECASE)
_SUSPECT = re.compile(r"RESOURCE_EXHAUSTED|\b429\b|quota", re.IGNORECASE)
_RESET = re.compile(r"Resets in ([0-9hms]+)")


class Verdict(enum.Enum):
    IGNORE = "ignore"
    QUOTA = "quota"
    SUSPECT = "suspect"


@dataclass(frozen=True)
class StopEvent:
    conversation_id: str
    model_name: str
    termination_reason: str
    error: str
    last_user_input: str = ""
    transcript_path: str = ""


def parse_event(line: str) -> StopEvent | None:
    """A Stop event from one payload line; None for anything else."""
    try:
        payload: object = json.loads(line)
    except ValueError:
        return None
    if not isinstance(payload, dict) or payload.get("hookEventName") != "Stop":
        return None

    def text(key: str) -> str:
        value = payload.get(key)
        return value if isinstance(value, str) else ""

    return StopEvent(
        conversation_id=text("conversationId"),
        model_name=text("modelName"),
        termination_reason=text("terminationReason"),
        error=text("error"),
        last_user_input=text("lastUserInput"),
        transcript_path=text("transcriptPath"),
    )


def classify(event: StopEvent) -> Verdict:
    if event.termination_reason != "ERROR":
        return Verdict.IGNORE
    if _QUOTA.search(event.error):
        return Verdict.QUOTA
    if _SUSPECT.search(event.error):
        return Verdict.SUSPECT
    return Verdict.IGNORE


def reset_hint(error: str) -> str | None:
    """The "33m32s" in "Resets in 33m32s", if present."""
    match = _RESET.search(error)
    return match.group(1) if match else None


class EventTail:
    """Incrementally reads the complete lines appended to an events file."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._offset = 0

    def poll(self) -> list[StopEvent]:
        try:
            with self._path.open("rb") as handle:
                handle.seek(self._offset)
                chunk = handle.read()
        except OSError:
            return []
        # A line still being written has no newline yet; leave it for the next poll.
        complete = chunk.rfind(b"\n") + 1
        self._offset += complete
        parsed = (
            parse_event(line) for line in chunk[:complete].decode("utf-8", "replace").splitlines()
        )
        return [event for event in parsed if event is not None]
