"""The agy lifecycle hooks agy-auto installs: Stop events for the supervisor, a guard warning.

agy runs each hook as `sh -c` with the event payload on stdin. The Stop hook appends the
payload to the file named by AGY_AUTO_EVENTS, which only a supervising agy-auto sets. The
PreInvocation hook warns, once, in an agy that no agy-auto supervises.

[INPUT]
- agylib.errors::UserFacingError (POS: 面向用户的错误)
- agylib.paths::HOOK_BIN, HOOKS_FILE (POS: 文件路径常量)
[OUTPUT]
- install / uninstall: 写入和移除钩子配置
- problem: 钩子目前无法生效时给出原因，已就位则返回 None
- HOOK_NAME / EVENTS_ENV / PASSTHROUGH_ENV: 钩子名与环境变量约定
[POS] agy 钩子配置。安装、移除并检查 agy-auto 使用的 Stop 钩子与 guard 钩子。
"""

from __future__ import annotations

import json
from pathlib import Path

from agylib.errors import UserFacingError
from agylib.osapi import IS_WINDOWS
from agylib.paths import GUARD_BIN, HOOK_BIN, HOOKS_FILE

HOOK_NAME = "agy-auto"
# Set by a supervising agy-auto: its agy reports quota errors through this file.
EVENTS_ENV = "AGY_AUTO_EVENTS"
# Set by agy-auto for an agy it deliberately leaves alone (print mode, a manual-only
# account, too few accounts to rotate): that session needs no warning.
PASSTHROUGH_ENV = "AGY_AUTO_PASSTHROUGH"
HOOK_TIMEOUT_SECONDS = 10


def _posix_command(name: str) -> str:
    # Fail open: a missing script must never break agy, so fall back to an empty reply.
    return f"[ -x ~/.local/bin/{name} ] && ~/.local/bin/{name} || echo '{{}}'"


def _windows_command(launcher: Path) -> str:
    """A bare path both cmd.exe and PowerShell run as a command: no quotes, so no spaces."""
    text = str(launcher)
    if " " in text and launcher.exists():
        from agylib.osapi import _win32

        text = _win32.short_path(text)
    return text


def hook_commands() -> tuple[str, str]:
    """(Stop, PreInvocation) commands for this system."""
    if IS_WINDOWS:
        return _windows_command(HOOK_BIN), _windows_command(GUARD_BIN)
    return _posix_command("agy-auto-hook"), _posix_command("agy-auto-guard")


class HookConfigError(UserFacingError):
    """hooks.json exists but cannot be safely edited."""


def hook_entry() -> dict[str, object]:
    def handler(command: str) -> list[dict[str, object]]:
        return [{"type": "command", "command": command, "timeout": HOOK_TIMEOUT_SECONDS}]

    stop, guard = hook_commands()
    return {"Stop": handler(stop), "PreInvocation": handler(guard)}


def _read(path: Path) -> dict[str, object]:
    if not path.exists():
        return {}
    try:
        content: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HookConfigError(
            "agy 的设置文件读取不了，为了安全没有做任何改动", f"{path} is not readable JSON: {exc}"
        ) from exc
    if not isinstance(content, dict):
        raise HookConfigError(
            "agy 的设置文件内容不符合要求，为了安全没有做任何改动",
            f"{path} does not hold a JSON object",
        )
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
        installed = _read(path).get(HOOK_NAME)
    except HookConfigError as exc:
        return exc.for_journal()
    if installed is None:
        return "未安装 agy 钩子，自动切换不会生效（运行 agy-auto --install-hook）"
    if installed != hook_entry():
        return "agy 钩子已过期，自动切换或未监管提示可能失效（运行 agy-auto --install-hook）"
    if not hook_bin.is_file():
        return f"钩子脚本 {hook_bin} 不存在，自动切换不会生效"
    return None
