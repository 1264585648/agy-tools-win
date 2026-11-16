"""The agy lifecycle hook that forwards Stop events to the supervising agy-auto.

agy runs the hook as `sh -c` with the event payload on stdin; the hook script appends
it to the file named by AGY_AUTO_EVENTS, which only a supervising agy-auto sets.
"""

from __future__ import annotations

import json
from pathlib import Path

from agylib.paths import HOOK_BIN, HOOKS_FILE

HOOK_NAME = "agy-auto"
EVENTS_ENV = "AGY_AUTO_EVENTS"
HOOK_TIMEOUT_SECONDS = 10
# Fail open: a missing script must never break agy, so fall back to an empty reply.
_HOOK_COMMAND = "[ -x ~/.local/bin/agy-auto-hook ] && ~/.local/bin/agy-auto-hook || echo '{}'"


class HookConfigError(RuntimeError):
    """hooks.json exists but cannot be safely edited."""


def hook_entry() -> dict[str, object]:
    return {
        "Stop": [{"type": "command", "command": _HOOK_COMMAND, "timeout": HOOK_TIMEOUT_SECONDS}]
    }


def _read(path: Path) -> dict[str, object]:
    if not path.exists():
        return {}
    try:
        content: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HookConfigError(f"{path} 无法读取为 JSON，未做任何改动") from exc
    if not isinstance(content, dict):
        raise HookConfigError(f"{path} 不是 JSON 对象，未做任何改动")
    return content


def _write(path: Path, data: dict[str, object]) -> None:
    """Atomic replace so agy never reads a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def install(path: Path = HOOKS_FILE) -> bool:
    """Add (or refresh) the agy-auto hook, keeping other hooks. True if the file changed."""
    data = _read(path)
    if data.get(HOOK_NAME) == hook_entry():
        return False
    data[HOOK_NAME] = hook_entry()
    _write(path, data)
    return True


def uninstall(path: Path = HOOKS_FILE) -> bool:
    """Remove only the agy-auto hook. True if the file changed."""
    data = _read(path)
    if HOOK_NAME not in data:
        return False
    del data[HOOK_NAME]
    if data:
        _write(path, data)
    else:
        path.unlink()
    return True


def problem(path: Path = HOOKS_FILE, hook_bin: Path = HOOK_BIN) -> str | None:
    """Why automatic switching cannot work right now; None when the hook is in place."""
    try:
        installed = _read(path).get(HOOK_NAME) == hook_entry()
    except HookConfigError as exc:
        return str(exc)
    if not installed:
        return "未安装 agy 钩子，自动切换不会生效（运行 agy-auto --install-hook）"
    if not hook_bin.is_file():
        return f"钩子脚本 {hook_bin} 不存在，自动切换不会生效"
    return None
