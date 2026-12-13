"""agy-core: the command line the desktop app drives everything through.

Short commands print one JSON object when they finish (`{"error": ...}` and exit status 1 on
failure). The long ones (refresh, add-account) print one `{"event": ...}` object per line.
`launch` is different: it becomes the terminal session itself.

[INPUT]
- agylib.accounts::AccountError, AccountStore, load_accounts, load_rotation_pool (POS:
  钥匙串槽位与账号仓库)
- agylib.add_account::AddAccountCancelledError, AddAccountError, recover_slot (POS: 添加账号流程)
- agylib.code_signin::CodeSignIn (POS: 不限时的浏览器登录添加账号)
- agylib.account_meta (POS: 账号备注)
- agylib.catalog::ModelCatalog (POS: 每账号模型清单)
- agylib.ide::all_status, open_client, VALID_TARGETS (POS: 客户端与 IDE 控制)
- agylib.discovery (POS: 账号发现)
- agylib.errors::UserFacingError (POS: 面向用户的错误)
- agylib.file_mutex::held, MutexTimeoutError (POS: 跨进程互斥)
- agylib.hooks (POS: agy 钩子配置)
- agylib.inventory (POS: 账号清单快照)
- agylib.journal::desktop_notification, Journal (POS: 切换日志与提醒)
- agylib.launch::Anchor, AUTO, choose_account, LaunchError (POS: 会话启动)
- agylib.paths::ACCOUNTS_FILE, AGY_BIN, EVENTS_DIR, HOOK_BIN, HOOKS_FILE, JOURNAL_FILE,
  LAUNCH_LOG_DIR, MANUAL_ONLY_FILE, MODELS_CACHE, QUOTA_CACHE, SLOT_OWNER_FILE (POS: 文件路径常量)
- agylib.refresh::Progress, refresh_stale, RefreshYieldedError (POS: 额度与清单刷新)
- agylib.roster (POS: 账号名单编辑)
- agylib.selection::pick_account (POS: 换号选择)
- agylib.session_status::SessionStatus (POS: 会话状态文件)
- agylib.supervisor::Supervisor (POS: 会话监管器)
- agylib.cloudcode::DirectQuotaSource (POS: 直连额度来源)
- agylib.tokens (POS: 刷新令牌)
- agylib.tools_quota::ToolsQuotaSource (POS: 外部额度来源)
- agylib.usage_cache::UsageCache (POS: 额度缓存)
[OUTPUT]
- main: agy-core 命令行入口
- Environment: 各命令使用的文件与依赖，测试时可替换
[POS] agy-core 命令行。桌面应用驱动一切所用的命令行：短命令输出一个 JSON，长任务逐行输出事件，launch
      在终端里监管一个会话。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from agylib import account_meta, discovery, hooks, ide, inventory, roster, tokens
from agylib.accounts import (
    AccountError,
    AccountStore,
    load_accounts,
    load_rotation_pool,
)
from agylib.add_account import (
    AddAccountCancelledError,
    AddAccountError,
    recover_slot,
)
from agylib.catalog import ModelCatalog
from agylib.cloudcode import DirectQuotaSource
from agylib.code_signin import CodeSignIn
from agylib.conversation_meta import SummaryReader
from agylib.errors import UserFacingError
from agylib.file_mutex import MutexTimeoutError, held
from agylib.journal import Journal, desktop_notification
from agylib.launch import AUTO, Anchor, LaunchError, choose_account
from agylib.paths import (
    ACCOUNT_META_FILE,
    ACCOUNTS_FILE,
    AGY_BIN,
    CLI_DATA_DIR,
    CLIENT_SWITCH_LOCK,
    EVENTS_DIR,
    HOOK_BIN,
    HOOKS_FILE,
    JOURNAL_FILE,
    LAUNCH_LOG_DIR,
    MANUAL_ONLY_FILE,
    MODELS_CACHE,
    QUOTA_CACHE,
    SLOT_OWNER_FILE,
)
from agylib.refresh import Progress, RefreshYieldedError, refresh_stale
from agylib.selection import pick_account
from agylib.session_status import SessionStatus
from agylib.supervisor import Supervisor
from agylib.tools_quota import ToolsQuotaSource
from agylib.usage_cache import UsageCache

_EXIT_CANCELLED = 130
_EXIT_NOT_STARTED = 2
_LOG_KEEP_SECONDS = 3 * 24 * 3600
_NOTIFICATION_TITLE = "Agy 管家"
# A switch (close, rewrite, restart) takes seconds; a second one waits for it rather than racing.
_SWITCH_WAIT_SECONDS = 45.0


@dataclass(frozen=True)
class Environment:
    """Everything the commands touch outside their own arguments (injected by tests)."""

    store: AccountStore = field(default_factory=AccountStore)
    accounts_file: Path = ACCOUNTS_FILE
    manual_only_file: Path = MANUAL_ONLY_FILE
    cache_path: Path = QUOTA_CACHE
    models_cache: Path = MODELS_CACHE
    owner_file: Path = SLOT_OWNER_FILE
    agy_bin: Path = AGY_BIN
    events_dir: Path = EVENTS_DIR
    launch_log_dir: Path = LAUNCH_LOG_DIR
    journal_file: Path = JOURNAL_FILE
    hooks_file: Path = HOOKS_FILE
    hook_bin: Path = HOOK_BIN
    cli_data_dir: Path | None = CLI_DATA_DIR
    discovery_places: discovery.Places | None = None  # None: look on this machine
    # Antigravity Tools data folders to take recent quota from; None: look on this machine.
    tools_dirs: list[Path] | None = None
    meta_file: Path = ACCOUNT_META_FILE
    switch_lock: Path = CLIENT_SWITCH_LOCK
    # Override detected client installs (classic / ide) or ACP dir in tests.
    client_installs: Mapping[str, ide.IdeInstall | None] | None = None
    acp_dir: Path | None = None


Handler = Callable[[argparse.Namespace, Environment], int]


def _emit(data: Mapping[str, object]) -> None:
    print(json.dumps(data, ensure_ascii=False), flush=True)


def _log(env: Environment, error: UserFacingError) -> None:
    """The app shows only the plain message; the journal keeps the technical cause."""
    Journal(env.journal_file).record(error.for_journal())


def _notify(message: str) -> None:
    desktop_notification(message, title=_NOTIFICATION_TITLE)


def _say_nothing(_line: str) -> None:
    """The app's banner says what the supervisor would otherwise print into the terminal."""


def _health(_args: argparse.Namespace, env: Environment) -> int:
    try:
        recovered = recover_slot(env.store, env.owner_file)
    except AccountError:
        recovered = False
    _emit(
        {
            "agy_installed": env.agy_bin.is_file(),
            "hook_problem": hooks.problem(env.hooks_file, env.hook_bin),
            "recovered_login": recovered,
        }
    )
    return 0


def _install_hook(_args: argparse.Namespace, env: Environment) -> int:
    _emit({"changed": hooks.install(env.hooks_file)})
    return 0


def _accounts(_args: argparse.Namespace, env: Environment) -> int:
    clients = ide.all_status(
        env.store,
        installs=env.client_installs,
        acp_dir=env.acp_dir,
        accounts_file=env.accounts_file,
    )
    snapshot = inventory.snapshot(
        env.store,
        time.time(),
        env.accounts_file,
        env.manual_only_file,
        env.cache_path,
        env.models_cache,
        clients=clients,
    )
    notes = account_meta.load_meta(env.meta_file)
    accounts = snapshot.get("accounts")
    if isinstance(accounts, list):
        snapshot["accounts"] = [
            {**entry, **notes.get(str(entry.get("email")), account_meta.AccountMeta()).to_json()}
            if isinstance(entry, dict)
            else entry
            for entry in accounts
        ]
    _emit(snapshot)
    return 0


def _conversations(args: argparse.Namespace, env: Environment) -> int:
    items = SummaryReader(env.cli_data_dir).recent(limit=args.limit)
    _emit({"conversations": [item.to_json() for item in items]})
    return 0


def _rotation(args: argparse.Namespace, env: Environment) -> int:
    if args.email not in load_accounts(env.accounts_file):
        _emit({"error": f"账号 {args.email} 不在账号列表中"})
        return 1
    roster.set_rotation(args.email, args.state == "on", env.manual_only_file)
    _emit({"ok": True})
    return 0


def _discover(_args: argparse.Namespace, env: Environment) -> int:
    candidates = discovery.discover(env.store, env.discovery_places, env.accounts_file)
    _emit({"candidates": [candidate.to_json() for candidate in candidates]})
    return 0


def _import_accounts(args: argparse.Namespace, env: Environment) -> int:
    emails = None if args.all else args.emails
    if emails == []:
        _emit({"error": "请指定要导入的账号，或使用 --all"})
        return 1
    imported = discovery.import_accounts(emails, env.store, env.discovery_places, env.accounts_file)
    _emit({"imported": imported})
    return 0


def _tokens(args: argparse.Namespace, env: Environment) -> int:
    found = tokens.account_tokens(env.store, args.emails, env.accounts_file)
    _emit({"tokens": [token.to_json() for token in found]})
    return 0


def _export_tokens(args: argparse.Namespace, env: Environment) -> int:
    found = tokens.account_tokens(env.store, args.emails, env.accounts_file)
    out = Path(args.out).expanduser()
    count = tokens.export_tokens(found, out)
    _emit({"exported": count, "path": str(out)})
    return 0


def _import_tokens(_args: argparse.Namespace, env: Environment) -> int:
    pasted = tokens.parse_token_text(sys.stdin.read())
    outcomes = tokens.import_tokens(pasted, env.store, env.accounts_file)
    _emit({"results": [outcome.to_json() for outcome in outcomes]})
    return 0


def _remove(args: argparse.Namespace, env: Environment) -> int:
    removed: list[str] = []
    try:
        for email in args.emails:
            roster.remove_account(email, env.accounts_file, env.manual_only_file)
            env.store.delete_backup(email)
            removed.append(email)
    finally:
        # Whatever was removed loses its notes too, even when a later one failed.
        if removed:
            account_meta.forget_meta(removed, env.meta_file)
    _emit({"ok": True, "removed": removed})
    return 0


def _set_meta(_args: argparse.Namespace, env: Environment) -> int:
    email, tags, note, country = account_meta.parse_meta_request(sys.stdin.read())
    if email not in load_accounts(env.accounts_file):
        _emit({"error": f"账号 {email} 不在账号列表中"})
        return 1
    meta = account_meta.set_meta(email, tags, note, env.meta_file, country=country)
    _emit({"email": email, **meta.to_json()})
    return 0


def _refresh(args: argparse.Namespace, env: Environment) -> int:
    all_accounts = load_accounts(env.accounts_file)
    target_email = (getattr(args, "email", "") or "").strip()
    if target_email and target_email not in all_accounts:
        _emit({"error": f"账号 {target_email} 不在账号列表中"})
        return 1
    targets = [target_email] if target_email else all_accounts

    def progress(step: Progress) -> None:
        _emit(
            {
                "event": "progress",
                "position": step.position,
                "total": step.total,
                "email": step.email,
            }
        )

    try:
        refresh_stale(
            env.store,
            targets,
            retain_accounts=all_accounts,
            force=args.force,
            background=True,
            on_progress=progress,
            cache_path=env.cache_path,
            catalog_path=env.models_cache,
            tools=ToolsQuotaSource(env.tools_dirs),
            direct=DirectQuotaSource(),
        )
    except RefreshYieldedError:
        _emit({"event": "yielded"})
        return 0
    _emit({"event": "done"})
    return 0


def _add_account(_args: argparse.Namespace, env: Environment) -> int:
    # The core makes and redeems the sign-in itself: agy's own sign-in gives up after 60 s.
    adder = CodeSignIn(env.store, _emit, sys.stdin.fileno(), accounts_file=env.accounts_file)
    try:
        added = adder.run()
    except AddAccountCancelledError:
        _emit({"event": "cancelled"})
        return _EXIT_CANCELLED
    except AddAccountError as exc:
        _log(env, exc)
        _emit({"event": "error", "message": str(exc)})
        return 1
    _emit(
        {
            "event": "added",
            "email": added.email,
            "is_new": added.is_new,
            "auth_method": added.auth_method,
        }
    )
    return 0


def _prune_logs(directory: Path) -> None:
    cutoff = time.time() - _LOG_KEEP_SECONDS
    for log in directory.glob("*.log"):
        try:
            if log.stat().st_mtime < cutoff:
                log.unlink()
        except OSError:
            continue


def _launch_client(args: argparse.Namespace, env: Environment) -> int:
    target: ide.ClientTarget = args.target
    account = (args.account or "").strip()
    email: str | None = None
    if account == AUTO:
        email = choose_account(
            AUTO,
            args.model,
            load_accounts(env.accounts_file),
            load_rotation_pool(env.accounts_file, env.manual_only_file),
            UsageCache.load(env.cache_path).last_known(),
            ModelCatalog.load(env.models_cache),
        )
    elif account:
        if account not in load_accounts(env.accounts_file):
            _emit({"error": f"账号 {account} 不在账号列表中"})
            return 1
        email = account
    install = env.client_installs.get(target) if env.client_installs is not None else None
    try:
        # The main window, the tray window and a scheduled check may all switch at once.
        with held(env.switch_lock, _SWITCH_WAIT_SECONDS):
            result = ide.open_client(
                env.store,
                email,
                target=target,
                install=install,
                acp_dir=env.acp_dir,
                on_step=lambda step: _emit({"event": "progress", "step": step}),
                force=args.force,
                launch=not args.no_start,
            )
    except MutexTimeoutError:
        _emit({"error": "另一个切换正在进行，请稍后再试"})
        return 1
    _emit({"event": "done", **result})
    return 0


def _launch(args: argparse.Namespace, env: Environment) -> int:
    if args.target != "cli":
        return _launch_client(args, env)
    if not args.account or not args.status_file:
        _emit({"error": "启动终端会话需要指定 --account 与 --status-file"})
        return _EXIT_NOT_STARTED
    status_file = Path(args.status_file)
    status = SessionStatus(status_file, "auto" if args.account == AUTO else "pinned", args.model)
    try:
        email = choose_account(
            args.account,
            args.model,
            load_accounts(env.accounts_file),
            load_rotation_pool(env.accounts_file, env.manual_only_file),
            UsageCache.load(env.cache_path).last_known(),
            ModelCatalog.load(env.models_cache),
        )
        try:
            os.chdir(args.cwd)
        except OSError as exc:
            raise LaunchError(f"找不到工作目录：{args.cwd}") from exc
    except LaunchError as exc:
        _log(env, exc)
        status.set("failed", str(exc))
        return _EXIT_NOT_STARTED
    env.launch_log_dir.mkdir(parents=True, exist_ok=True)
    _prune_logs(env.launch_log_dir)
    supervisor = Supervisor(
        agy_bin=env.agy_bin,
        store=env.store,
        pool=lambda: load_rotation_pool(env.accounts_file, env.manual_only_file).accounts,
        pick=pick_account,
        catalog=lambda: ModelCatalog.load(env.models_cache),
        journal=Journal(env.journal_file, _notify),
        events_dir=env.events_dir,
        anchor=Anchor(email, env.launch_log_dir / f"{status_file.stem}.log"),
        pinned=args.account != AUTO,
        status=status,
        say=_say_nothing,
        app_data_dir=env.cli_data_dir,
        initial_conversation_id=args.resume,
    )
    agy_args = ["--model", args.model] if args.model else []
    if args.resume:
        agy_args.append(f"--conversation={args.resume}")
    return supervisor.run(agy_args)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agy-core", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("health").set_defaults(run=_health)
    commands.add_parser("install-hook").set_defaults(run=_install_hook)
    commands.add_parser("accounts").set_defaults(run=_accounts)
    conversations = commands.add_parser("conversations")
    conversations.add_argument("--limit", type=int, default=20)
    conversations.set_defaults(run=_conversations)
    commands.add_parser("add-account").set_defaults(run=_add_account)

    refresh = commands.add_parser("refresh")
    refresh.add_argument("--force", action="store_true")
    refresh.add_argument("--email", default="", help="refresh only this account")
    refresh.set_defaults(run=_refresh)

    rotation = commands.add_parser("rotation")
    rotation.add_argument("email")
    rotation.add_argument("state", choices=("on", "off"))
    rotation.set_defaults(run=_rotation)

    commands.add_parser("discover").set_defaults(run=_discover)
    import_accounts = commands.add_parser("import-accounts")
    import_accounts.add_argument("emails", nargs="*")
    import_accounts.add_argument("--all", action="store_true", help="every new account found")
    import_accounts.set_defaults(run=_import_accounts)

    show_tokens = commands.add_parser("tokens", help="refresh tokens of the given accounts")
    show_tokens.add_argument("emails", nargs="*", help="accounts (every account when none)")
    show_tokens.set_defaults(run=_tokens)
    export = commands.add_parser("export-tokens", help="write refresh tokens to a JSON file")
    export.add_argument("--out", required=True)
    export.add_argument("emails", nargs="*", help="accounts (every account when none)")
    export.set_defaults(run=_export_tokens)
    commands.add_parser(
        "import-tokens", help="add accounts from refresh tokens read on stdin"
    ).set_defaults(run=_import_tokens)

    remove = commands.add_parser("remove")
    remove.add_argument("emails", nargs="+")
    remove.set_defaults(run=_remove)
    commands.add_parser(
        "set-meta", help="save an account's tags and note, read as JSON on stdin"
    ).set_defaults(run=_set_meta)

    launch = commands.add_parser("launch")
    launch.add_argument(
        "--target",
        choices=("cli", *ide.VALID_TARGETS),
        default="cli",
        help="what to open: cli (agy terminal), classic (desktop), ide (Antigravity IDE), acp",
    )
    launch.add_argument("--account", default="", help="an e-mail, 'auto' to rotate, or empty")
    launch.add_argument("--status-file", default="")
    launch.add_argument("--model", default="")
    launch.add_argument("--cwd", default=".")
    launch.add_argument("--resume", default="", help="conversation id to reopen")
    launch.add_argument(
        "--no-start",
        action="store_true",
        help="switching a client that is not running: replace its sign-in but do not start it",
    )
    launch.add_argument(
        "--force",
        action="store_true",
        help="switching a client: end it outright when it will not quit (unsaved edits are lost)",
    )
    launch.set_defaults(run=_launch)
    return parser


def main(argv: Sequence[str], env: Environment | None = None) -> int:
    args = _parser().parse_args(argv)
    handler: Handler = args.run
    env = env or Environment()
    try:
        return handler(args, env)
    except UserFacingError as exc:
        _log(env, exc)
        _emit({"error": str(exc)})
        return 1
