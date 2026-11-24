"""Filesystem locations shared by every agy tool.

[INPUT] 无项目内依赖
[OUTPUT]
- 路径常量: ACCOUNTS_FILE、QUOTA_CACHE、MODELS_CACHE、STATE_DIR 等
[POS] 文件路径常量。所有 agy 工具共用的文件与目录位置。
"""

from pathlib import Path

_HOME = Path.home()

SPARKLE_DIR = _HOME / "Library/Application Support/sparkle"
ACCOUNTS_FILE = SPARKLE_DIR / "agy-accounts.txt"
# Accounts listed here (one e-mail per line) are only ever used when chosen by hand.
MANUAL_ONLY_FILE = SPARKLE_DIR / "agy-manual-only.txt"
QUOTA_GEMINI_DIR = SPARKLE_DIR / "agy-quota"

AGY_BIN = _HOME / ".local/bin/agy"
HOOK_BIN = _HOME / ".local/bin/agy-auto-hook"
GUARD_BIN = _HOME / ".local/bin/agy-auto-guard"
REAL_GEMINI_DIR = _HOME / ".gemini"
CLI_DATA_DIR = REAL_GEMINI_DIR / "antigravity-cli"
HOOKS_FILE = REAL_GEMINI_DIR / "config/hooks.json"

STATE_DIR = _HOME / ".cache/agy-tools"
PROBE_BIN_DIR = STATE_DIR / "probe-bin"
LOCK_FILE = STATE_DIR / "slot.lock"
QUOTA_CACHE = STATE_DIR / "quota_cache.json"
# Names the account to put back if a sign-in attempt dies while the slot is empty.
SLOT_OWNER_FILE = STATE_DIR / "slot-owner"
EVENTS_DIR = STATE_DIR / "events"
LAUNCH_LOG_DIR = STATE_DIR / "launch-logs"
MODELS_CACHE = STATE_DIR / "models.json"
GUARD_DIR = STATE_DIR / "guard"
JOURNAL_FILE = STATE_DIR / "events.log"
VERIFIED_FILE = STATE_DIR / "verified.json"
