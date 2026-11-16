"""agy-auto: run agy and keep the session going when an account runs out of quota."""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from typing import NoReturn

from agylib import hooks, selftest
from agylib.accounts import AccountStore, load_accounts
from agylib.argv import should_supervise
from agylib.journal import Journal
from agylib.paths import AGY_BIN, EVENTS_DIR, HOOK_BIN, HOOKS_FILE, MANUAL_ONLY_FILE
from agylib.selection import pick_account
from agylib.supervisor import Supervisor

# Shell convention for a process ended by Ctrl-C (128 + SIGINT).
_EXIT_INTERRUPTED = 130


def _exec_agy(args: Sequence[str]) -> NoReturn:
    """Become agy itself: used whenever supervision would add nothing."""
    agy = str(AGY_BIN)
    try:
        os.execv(agy, [agy, *args])
    except OSError as exc:
        print(f"agy-auto: 无法启动 {AGY_BIN}: {exc}", file=sys.stderr)
        sys.exit(127)


def _install_hook() -> int:
    try:
        changed = hooks.install()
    except hooks.HookConfigError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"已安装 agy 钩子: {HOOKS_FILE}" if changed else f"agy 钩子已是最新: {HOOKS_FILE}")
    if not HOOK_BIN.is_file():
        print(f"注意: 钩子脚本 {HOOK_BIN} 不存在，自动切换暂不会生效", file=sys.stderr)
    return 0


def _uninstall_hook() -> int:
    try:
        changed = hooks.uninstall()
    except hooks.HookConfigError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"已移除 agy 钩子: {HOOKS_FILE}" if changed else "没有需要移除的 agy 钩子")
    return 0


def _launch(args: Sequence[str]) -> int:
    manual_only = frozenset(load_accounts(MANUAL_ONLY_FILE))
    accounts = [email for email in load_accounts() if email not in manual_only]
    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    if len(accounts) < 2 or not should_supervise(args, interactive):
        _exec_agy(args)
    supervisor = Supervisor(
        agy_bin=AGY_BIN,
        store=AccountStore(),
        accounts=accounts,
        pick=pick_account,
        journal=Journal(),
        events_dir=EVENTS_DIR,
    )
    # A manual-only account is neither rotated to nor away from: the user chose it, so a
    # session on it is plain agy. The slot is read once other tools have finished switching
    # accounts, as it is for the agy about to start; a transient login must not decide this.
    try:
        current = supervisor.settled_account()
    except KeyboardInterrupt:
        # Cancelled while waiting for another tool; agy was never started.
        return _EXIT_INTERRUPTED
    if current in manual_only:
        print(f"[agy-auto] {current} 为手动账号，不参与自动轮换，本次不监管", file=sys.stderr)
        _exec_agy(args)
    for warning in (hooks.problem(), selftest.unverified_hint()):
        if warning:
            print(f"[agy-auto] {warning}", file=sys.stderr)
    return supervisor.run(args)


def main(argv: Sequence[str]) -> int:
    command = argv[0] if argv else ""
    if command == "--install-hook":
        return _install_hook()
    if command == "--uninstall-hook":
        return _uninstall_hook()
    if command == "--selftest":
        return selftest.run()
    return _launch(argv)
