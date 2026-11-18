#!/usr/bin/env python3
"""A scripted stand-in for agy, used by the supervisor tests.

FAKE_AGY_PLAN names a JSON file:
  {"record": <file>, "keychain": <file>, "launches": [Step, ...]}
Launch N follows Step N (see the TypedDicts below). Every launch appends
{"argv", "slot", "events_env", "events_mode", "pid", "helper_pids", "t"} to the record file.
"""

from __future__ import annotations

import base64
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import TypedDict

DEFAULT_CONVERSATION = "conv-0001-aaaa"


class Event(TypedDict, total=False):
    """A Stop payload delivered the way the real hook does: one JSON line in $AGY_AUTO_EVENTS."""

    after: float  # seconds after launch
    reason: str  # terminationReason, default "ERROR"
    error: str
    conversation_id: str


class Step(TypedDict, total=False):
    events: list[Event]
    exit_after: float  # seconds after launch; absent means run until signalled
    exit_code: int  # status used with exit_after
    ignore_term: bool  # only SIGKILL stops it
    remove_wrapper: str  # file deleted at start, to simulate agy disappearing
    helpers: int  # long-lived child processes, like MCP servers; they outlive a stopped agy
    write_back: bool  # store a refreshed token in the slot at start-up, as agy does
    signed_in_as: str  # account named in the log line, instead of the slot's
    skip_sign_in_log: bool  # never report a login


def slot_email(keychain_file: str) -> str:
    """Account in the fake keychain's live slot (mirrors how agy reads it at startup)."""
    items = json.loads(Path(keychain_file).read_text(encoding="utf-8"))
    body = items["gemini|antigravity"].removeprefix("go-keyring-base64:")
    return str(json.loads(base64.b64decode(body))["id_token_email"])


def write_back(keychain_file: str) -> None:
    """Replace the slot's access token, like agy storing the token it just refreshed."""
    path = Path(keychain_file)
    items = json.loads(path.read_text(encoding="utf-8"))
    prefix = "go-keyring-base64:"
    payload = json.loads(base64.b64decode(items["gemini|antigravity"].removeprefix(prefix)))
    payload["token"]["access_token"] = "refreshed"
    items["gemini|antigravity"] = prefix + base64.b64encode(json.dumps(payload).encode()).decode()
    path.write_text(json.dumps(items), encoding="utf-8")


def log_file_of(argv: list[str]) -> Path | None:
    for position, token in enumerate(argv):
        if token == "--log-file" and position + 1 < len(argv):
            return Path(argv[position + 1])
        if token.startswith("--log-file="):
            return Path(token.removeprefix("--log-file="))
    return None


def deliver(event: Event) -> None:
    payload = {
        "hookEventName": "Stop",
        "conversationId": event.get("conversation_id", DEFAULT_CONVERSATION),
        "modelName": "gemini-3.8-flash-high",
        "terminationReason": event.get("reason", "ERROR"),
        "error": event.get("error", ""),
    }
    with Path(os.environ["AGY_AUTO_EVENTS"]).open("a", encoding="utf-8") as sink:
        sink.write(json.dumps(payload) + "\n")


def main() -> None:
    started = time.monotonic()
    plan = json.loads(Path(os.environ["FAKE_AGY_PLAN"]).read_text(encoding="utf-8"))
    record = Path(plan["record"])
    index = len(record.read_text(encoding="utf-8").splitlines()) if record.exists() else 0
    launches: list[Step] = plan["launches"]
    step: Step = launches[index] if index < len(launches) else {"exit_after": 0.1}

    # Handlers first: the record line is the tests' "ready" signal, so a signal sent right
    # after it must already find the handler in place.
    if step.get("ignore_term"):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    else:
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    idle = [sys.executable, "-c", "import time; time.sleep(1000)"]
    helpers = [subprocess.Popen(idle) for _ in range(step.get("helpers", 0))]
    events_env = os.environ.get("AGY_AUTO_EVENTS")
    entry = {
        "argv": sys.argv[1:],
        "slot": slot_email(plan["keychain"]),
        "events_env": events_env,
        "events_mode": Path(events_env).stat().st_mode & 0o777 if events_env else None,
        "pid": os.getpid(),
        "helper_pids": [helper.pid for helper in helpers],
        "t": time.time(),
    }
    with record.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")

    log_file = log_file_of(sys.argv[1:])
    if step.get("write_back"):
        write_back(plan["keychain"])
    if log_file is not None and not step.get("skip_sign_in_log"):
        account = step.get("signed_in_as", str(entry["slot"]))
        log_file.write_text(f"OAuth: authenticated successfully as {account}\n", encoding="utf-8")

    if "remove_wrapper" in step:
        Path(step["remove_wrapper"]).unlink()

    for event in sorted(step.get("events", []), key=lambda e: e["after"]):
        time.sleep(max(0.0, started + event["after"] - time.monotonic()))
        deliver(event)

    if "exit_after" in step:
        time.sleep(max(0.0, started + step["exit_after"] - time.monotonic()))
        sys.exit(step.get("exit_code", 0))
    while True:
        time.sleep(0.05)


if __name__ == "__main__":
    main()
