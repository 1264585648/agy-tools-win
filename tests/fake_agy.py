#!/usr/bin/env python3
"""A scripted stand-in for agy (stdlib only; runs as its own process).

FAKE_AGY_PLAN names a JSON file:
  {"record": <file>, "keychain": <file>, "launches": [Step, ...]}
Launch N follows Step N:
  {"quota": true}        deliver a quota-exhausted Stop event, then wait to be stopped
  {"exit_code": 3}       exit at once with that status
  {"print": "text"}      print text (then keep running for add-account tests)
  {"sleep": 5}           keep running that long
Every launch appends {"argv", "slot", "pid"} to the record file.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

CONVERSATION = "conv-0001-aaaa"
QUOTA_ERROR = (
    "generating and executing: RESOURCE_EXHAUSTED (code 429): Individual quota reached. "
    "Resets in 33m32s."
)


def _slot_email(keychain: Path) -> str:
    try:
        items = json.loads(keychain.read_text(encoding="utf-8"))
        raw = items.get("gemini|antigravity", "")
        return str(json.loads(raw).get("id_token_email", "")) if raw else ""
    except (OSError, ValueError):
        return ""


def main() -> int:
    plan_path = os.environ.get("FAKE_AGY_PLAN")
    if not plan_path:
        sys.stdout.write("fake agy: no plan\n")
        sys.stdout.flush()
        time.sleep(float(os.environ.get("FAKE_AGY_SLEEP", "30")))
        return 0
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    record = Path(plan["record"])
    index = len(record.read_text(encoding="utf-8").splitlines()) if record.exists() else 0
    step = plan["launches"][min(index, len(plan["launches"]) - 1)]
    entry = {"argv": sys.argv[1:], "slot": _slot_email(Path(plan["keychain"])), "pid": os.getpid()}
    with record.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")
    if "exit_code" in step:
        return int(step["exit_code"])
    if "print" in step:
        sys.stdout.write(step["print"])
        sys.stdout.flush()
    if step.get("quota"):
        time.sleep(0.1)
        payload = {
            "hookEventName": "Stop",
            "conversationId": CONVERSATION,
            "modelName": "gemini-3.8-flash-high",
            "terminationReason": "ERROR",
            "error": QUOTA_ERROR,
        }
        with Path(os.environ["AGY_AUTO_EVENTS"]).open("a", encoding="utf-8") as sink:
            sink.write(json.dumps(payload) + "\n")
    time.sleep(float(step.get("sleep", 30)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
