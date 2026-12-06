"""agy-who / agy-use: show and switch the live agy account.

[INPUT]
- agylib.accounts::AccountError, AccountStore, load_accounts (POS: 钥匙串槽位与账号仓库)
- agylib.cli_quota (POS: 额度概览命令)
- agylib.discovery (POS: 账号发现)
[OUTPUT]
- who_main / use_main: 两个命令的入口（agy-use --discover / --import 发现并导入账号）
[POS] 账号查看与切换命令。agy-who / agy-use：显示和切换当前登录的 agy 账号。
"""

from __future__ import annotations

import sys
from collections.abc import Sequence

from agylib import cli_quota, discovery
from agylib.accounts import AccountError, AccountStore, load_accounts

_DEFAULT_DOMAIN = "gmail.com"


def who_main() -> int:
    try:
        email = AccountStore().current_email()
    except AccountError as exc:
        print(exc.for_journal(), file=sys.stderr)
        return 1
    if email is None:
        print("not signed in")
        return 1
    print(email)
    return 0


def _choose(current: str, accounts: Sequence[str]) -> str | None:
    """Numbered menu with the current account first; None when the user cancels."""
    options = [current, *(a for a in accounts if a != current)] if current else list(accounts)
    print(f"选择 agy 账号（当前: {current}）")
    for number, email in enumerate(options, 1):
        print(f"{number}) {email}")
    while True:
        try:
            reply = input("输入序号（q 取消）: ").strip()
        except EOFError:
            return None
        if reply == "q":
            return None
        if reply.isdigit() and 1 <= int(reply) <= len(options):
            return options[int(reply) - 1]
        print("无效选择，请重新输入")


_STATUS_LABELS = {
    discovery.STATUS_NEW: "可导入",
    discovery.STATUS_IN_POOL: "已在账号池",
    discovery.STATUS_BLOCKED: "状态异常（可导入）",
}


def _print_candidates(candidates: Sequence[discovery.Candidate]) -> None:
    if not candidates:
        print("没有在本机发现 agy 账号")
        return
    for candidate in candidates:
        label = _STATUS_LABELS.get(candidate.status, candidate.status)
        detail = candidate.reason or " + ".join(candidate.sources)
        tier = f" [{candidate.tier}]" if candidate.tier else ""
        print(f"{label:<6} {candidate.email}{tier}  {detail}")


def discover_main(argv: Sequence[str]) -> int:
    """agy-use --discover: list; agy-use --import [--all | e-mail ...]: add to the pool."""
    try:
        if argv[0] == "--discover":
            _print_candidates(discovery.discover())
            return 0
        rest = list(argv[1:])
        if not rest:
            print("用法: agy-use --import --all | agy-use --import <邮箱> ...")
            return 2
        emails = None if rest == ["--all"] else rest
        imported = discovery.import_accounts(emails)
    except AccountError as exc:
        print(exc.for_journal(), file=sys.stderr)
        return 1
    print(f"已导入 {len(imported)} 个账号" + (": " + ", ".join(imported) if imported else ""))
    return 0


def use_main(argv: Sequence[str]) -> int:
    if argv and argv[0] in ("--discover", "--import"):
        return discover_main(argv)
    store = AccountStore()
    try:
        current = store.current_email() or ""
    except AccountError:
        current = ""

    target = argv[0] if argv else _choose(current, load_accounts())
    if target is None:
        print("已取消")
        return 0
    if "@" not in target:
        target = f"{target}@{_DEFAULT_DOMAIN}"

    if target == current:
        print(f"当前已经是 {target}")
        return cli_quota.main([])

    try:
        with store.locked():
            store.activate(target)
    except AccountError as exc:
        print(exc.for_journal())
        return 1
    print(f"已切换: {target}")
    return cli_quota.main([])
