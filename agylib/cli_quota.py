"""agyq: quota overview of every account (cached) or of the current one."""

from __future__ import annotations

import atexit
import contextlib
import os
import sys
import time
from collections.abc import Sequence

from agylib import quota, terminal
from agylib.accounts import AccountError, AccountStore, load_accounts
from agylib.paths import AGY_BIN, QUOTA_GEMINI_DIR
from agylib.render import render_matrix_view, render_single_view


def _current_user(store: AccountStore) -> str:
    try:
        return store.current_email() or ""
    except AccountError:
        return ""


def _show_progress(index: int, total: int, email: str) -> None:
    sys.stderr.write(f"\r\033[K\033[36m[{index}/{total}]\033[0m 正在查询 \033[1m{email}\033[0m...")
    sys.stderr.flush()


def _exec_raw(rest: Sequence[str]) -> None:
    quota.prepare_quota_dir()
    prompt = (rest[0] if rest else "") or "/usage"
    agy = str(AGY_BIN)
    os.execv(
        agy, [agy, "--gemini_dir", str(QUOTA_GEMINI_DIR), "-p", prompt, "--print-timeout", "20s"]
    )


def main(argv: Sequence[str]) -> int:
    args = list(argv)
    if args[:1] == ["--raw"]:
        _exec_raw(args[1:])

    terminal.sane()
    atexit.register(terminal.sane)

    is_tty = sys.stdout.isatty() or os.environ.get("COLORTERM") is not None
    store = AccountStore()
    current_user = _current_user(store)
    accounts = load_accounts()
    force_refresh = "-f" in args or "--refresh" in args
    single_current = "-c" in args or "--current" in args

    if single_current or len(accounts) <= 1:
        result = quota.query_usage()
        render_single_view(result.stdout or result.stderr, is_tty, current_user)
        return 0

    cached = None if force_refresh else quota.load_fresh_cache()
    if cached is not None:
        data, age = cached
        render_matrix_view(data, current_user, is_tty, cache_age_sec=age)
        return 0

    started = time.time()
    try:
        data = quota.refresh_all(store, accounts, on_progress=_show_progress)
    except AccountError as exc:
        print(exc, file=sys.stderr)
        return 1
    finally:
        sys.stderr.write("\r\033[K")
        sys.stderr.flush()
        terminal.sane()

    # A cache that cannot be written only costs the next run a refresh.
    with contextlib.suppress(OSError):
        quota.save_cache(data, started)
    render_matrix_view(data, current_user, is_tty, cache_age_sec=0)
    return 0
