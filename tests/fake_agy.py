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
import tempfile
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
    model_name: str  # default: a Gemini 3.8 Flash id
    fully_idle: bool


class LogLine(TypedDict):
    """A log line appended to `--log-file` at a scheduled time offset."""

    after: float
    line: str


class DetachedHelper(TypedDict):
    """A background command spawned in its own session, like agy's `run_command`."""

    after: float
    duration: float


class Step(TypedDict, total=False):
    events: list[Event]
    log_lines: list[LogLine]
    detached_helpers: list[DetachedHelper]
    exit_after: float  # seconds after launch; absent means run until signalled
    exit_code: int  # status used with exit_after
    ignore_term: bool  # only SIGKILL stops it
    remove_wrapper: str  # file deleted at start, to simulate agy disappearing
    helpers: int  # long-lived child processes, like MCP servers; they outlive a stopped agy
    write_back: bool  # store a refreshed token in the slot at start-up, as agy does
    signed_in_as: str  # account named in the log line, instead of the slot's
    skip_sign_in_log: bool  # never report a login
    # An empty slot makes agy ask for a Google sign-in; these decide how that ends.
    login_email: str  # the account that signs in
    login_code: str  # the authorization code that completes it when pasted
    login_auto_after: float  # seconds until it completes by itself, as through the browser
    login_refresh: str  # refresh token of the new login (default "fresh")
    adopt_email: str  # instead, store a login another session wrote back (known refresh token)


def save_keychain(path: Path, items: dict[str, str]) -> None:
    """Replace the keychain file in one step.

    The test process polls the file while this one writes it; writing in place would let it
    read the file after it is truncated and before it is filled.
    """
    handle, staged = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        json.dump(items, stream)
    Path(staged).replace(path)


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
    save_keychain(path, items)


def slot_is_empty(keychain_file: str) -> bool:
    path = Path(keychain_file)
    items = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return "gemini|antigravity" not in items


def store_login(keychain_file: str, email: str, refresh: str) -> None:
    path = Path(keychain_file)
    items = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    payload = {
        "token": {"access_token": "new-login", "refresh_token": refresh},
        "auth_method": "consumer",
        "id_token_email": email,
    }
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    items["gemini|antigravity"] = "go-keyring-base64:" + encoded
    save_keychain(path, items)


def sign_in(step: Step, plan: dict[str, object]) -> None:
    """What agy does with an empty slot: print the sign-in prompt, then wait for a login."""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    entry = {"argv": sys.argv[1:], "slot": None, "pid": os.getpid(), "t": time.time()}
    with Path(str(plan["record"])).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")
    keychain = str(plan["keychain"])
    print(
        "Authentication required. Please visit the URL to log in:\n"
        "  https://accounts.google.com/o/oauth2/auth?client_id=x&state=y\n\n"
        "Waiting for authentication (timeout 60s)...\n"
        "Or, paste the authorization code here and press Enter:",
        flush=True,
    )
    if "adopt_email" in step:
        store_login(keychain, step["adopt_email"], "refresh")
        sys.exit(0)
    if "login_auto_after" in step:
        time.sleep(step["login_auto_after"])
        store_login(keychain, step["login_email"], step.get("login_refresh", "fresh"))
        sys.exit(0)
    code = sys.stdin.readline().strip()
    if code and code == step.get("login_code"):
        store_login(keychain, step["login_email"], step.get("login_refresh", "fresh"))
        sys.exit(0)
    print("OAuth: token exchange failed", flush=True)
    sys.exit(1)


def log_file_of(argv: list[str]) -> Path | None:
    for position, token in enumerate(argv):
        if token == "--log-file" and position + 1 < len(argv):
            return Path(argv[position + 1])
        if token.startswith("--log-file="):
            return Path(token.removeprefix("--log-file="))
    return None


def deliver(event: Event) -> None:
    payload: dict[str, object] = {
        "hookEventName": "Stop",
        "conversationId": event.get("conversation_id", DEFAULT_CONVERSATION),
        "modelName": event.get("model_name", "gemini-3.8-flash-high"),
        "terminationReason": event.get("reason", "ERROR"),
        "error": event.get("error", ""),
    }
    if "fully_idle" in event:
        payload["fullyIdle"] = event["fully_idle"]
    with Path(os.environ["AGY_AUTO_EVENTS"]).open("a", encoding="utf-8") as sink:
        sink.write(json.dumps(payload) + "\n")


def main() -> None:
    started = time.monotonic()
    plan = json.loads(Path(os.environ["FAKE_AGY_PLAN"]).read_text(encoding="utf-8"))
    record = Path(plan["record"])
    index = len(record.read_text(encoding="utf-8").splitlines()) if record.exists() else 0
    launches: list[Step] = plan["launches"]
    step: Step = launches[index] if index < len(launches) else {"exit_after": 0.1}
    if slot_is_empty(plan["keychain"]):
        sign_in(step, plan)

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
        "cwd": str(Path.cwd()),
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

    events_to_run = sorted(step.get("events", []), key=lambda item: item["after"])
    logs_to_run = (
        sorted(step.get("log_lines", []), key=lambda item: item["after"])
        if log_file is not None
        else []
    )
    helpers_to_run = sorted(step.get("detached_helpers", []), key=lambda item: item["after"])
    actions: list[tuple[float, int, Event | LogLine | DetachedHelper]] = [
        (item["after"], 0, item) for item in logs_to_run
    ]
    actions.extend((item["after"], 1, item) for item in helpers_to_run)
    actions.extend((item["after"], 2, item) for item in events_to_run)
    detached_procs: list[subprocess.Popen[bytes]] = []
    for after, kind, payload in sorted(actions, key=lambda entry: (entry[0], entry[1])):
        time.sleep(max(0.0, started + after - time.monotonic()))
        if kind == 0 and log_file is not None:
            log_item: LogLine = payload  # type: ignore[assignment]
            with log_file.open("a", encoding="utf-8") as handle:
                handle.write(f"{log_item['line']}\n")
        elif kind == 1:
            helper_item: DetachedHelper = payload  # type: ignore[assignment]
            detached_procs.append(
                subprocess.Popen(
                    [sys.executable, "-c", f"import time; time.sleep({helper_item['duration']})"],
                    start_new_session=True,
                )
            )
        elif kind == 2:
            deliver(payload)  # type: ignore[arg-type]

    for proc in detached_procs:
        proc.wait()

    if "exit_after" in step:
        time.sleep(max(0.0, started + step["exit_after"] - time.monotonic()))
        sys.exit(step.get("exit_code", 0))
    while True:
        time.sleep(0.05)


if __name__ == "__main__":
    main()
