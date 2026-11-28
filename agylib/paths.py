"""Filesystem locations shared by every agy tool.

[INPUT]
- agylib.osapi::IS_WINDOWS (POS: 系统适配层)
[OUTPUT]
- 路径常量: ACCOUNTS_FILE、QUOTA_CACHE、ACCOUNT_META_FILE、MODELS_CACHE、STATE_DIR、SETTINGS_FILE 等
[POS] 文件路径常量。所有 agy 工具共用的文件与目录位置（跨平台支持 Windows 与 macOS）。
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from agylib.osapi import IS_WINDOWS

_HOME = Path.home()


def _locate_agy_bin(home: Path) -> Path:
    if IS_WINDOWS:
        local_appdata = Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local"))
        default_win = local_appdata / "agy/bin/agy.exe"
        if default_win.is_file():
            return default_win
        found = shutil.which("agy.exe") or shutil.which("agy")
        return Path(found) if found else default_win
    default_mac = home / ".local/bin/agy"
    if default_mac.is_file():
        return default_mac
    found = shutil.which("agy")
    return Path(found) if found else default_mac


if IS_WINDOWS:
    _LOCAL_APPDATA = Path(os.environ.get("LOCALAPPDATA", _HOME / "AppData/Local"))
    _AGY_ROOT = _LOCAL_APPDATA / "agy-tools"
    SPARKLE_DIR = _AGY_ROOT / "config"
    STATE_DIR = _AGY_ROOT / "cache"
    BIN_INSTALL_DIR = _AGY_ROOT / "bin"
    HOOK_BIN = BIN_INSTALL_DIR / "agy-auto-hook.cmd"
    GUARD_BIN = BIN_INSTALL_DIR / "agy-auto-guard.cmd"
else:
    SPARKLE_DIR = _HOME / "Library/Application Support/sparkle"
    STATE_DIR = _HOME / ".cache/agy-tools"
    BIN_INSTALL_DIR = _HOME / ".local/bin"
    HOOK_BIN = BIN_INSTALL_DIR / "agy-auto-hook"
    GUARD_BIN = BIN_INSTALL_DIR / "agy-auto-guard"

ACCOUNTS_FILE = SPARKLE_DIR / "agy-accounts.txt"
# Accounts listed here (one e-mail per line) are only ever used when chosen by hand.
MANUAL_ONLY_FILE = SPARKLE_DIR / "agy-manual-only.txt"
QUOTA_GEMINI_DIR = SPARKLE_DIR / "agy-quota"
SETTINGS_FILE = SPARKLE_DIR / "settings.json"

AGY_BIN = _locate_agy_bin(_HOME)
REAL_GEMINI_DIR = _HOME / ".gemini"
CLI_DATA_DIR = REAL_GEMINI_DIR / "antigravity-cli"
HOOKS_FILE = REAL_GEMINI_DIR / "config/hooks.json"

# External Antigravity Tools (lbjlaq) pool directory for one-click import / sync
LEGACY_TOOLS_DIR = _HOME / ".antigravity_tools"

PROBE_BIN_DIR = STATE_DIR / "probe-bin"
LOCK_FILE = STATE_DIR / "slot.lock"
QUOTA_CACHE = STATE_DIR / "quota_cache.json"
ACCOUNT_META_FILE = STATE_DIR / "account-meta.json"
CLIENT_SWITCH_LOCK = STATE_DIR / "client-switch.lock"
# Names the account to put back if a sign-in attempt dies while the slot is empty.
SLOT_OWNER_FILE = STATE_DIR / "slot-owner"
EVENTS_DIR = STATE_DIR / "events"
LAUNCH_LOG_DIR = STATE_DIR / "launch-logs"
MODELS_CACHE = STATE_DIR / "models.json"
GUARD_DIR = STATE_DIR / "guard"
JOURNAL_FILE = STATE_DIR / "events.log"
VERIFIED_FILE = STATE_DIR / "verified.json"
