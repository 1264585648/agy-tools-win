"""Starting and switching Antigravity clients: Desktop (`classic`), IDE (`ide`), and Plugin (`acp`).

Follows Antigravity Tools (`Antigravity-Manager`) across all three targets:
- `classic` (Antigravity desktop client): >= 2.0 writes OS Keyring (`gemini:antigravity`),
  dual-writes `state.vscdb` when present, and syncs `~/.gemini/` fallback files; < 2.0 uses
  `state.vscdb` + fallback files.
- `ide` (Antigravity IDE, VS Code architecture): strictly isolated paths/processes from classic;
  writes `state.vscdb`, OS Keyring (`gemini:antigravity`), and `~/.gemini/` fallback files.
- `acp` (JetBrains / IDE plugin): writes `~/.gemini/antigravity-acp/acp_token.json` &
  `settings.json` and restarts running `agy_acp_server` processes.

When `classic` or `ide` is already running, switching first tries a hot switch (write credentials,
terminate only descendant `language_server` / `agy --hub` subprocesses, re-assert credentials, and
wait for the supervisor to respawn it) so the main window and unsaved edits stay intact. If hot
switch is unavailable, it falls back to a polite close (never force-killing the main window) and
relaunch.

[INPUT]
- agylib.accounts::AccountError, AccountStore, decode_login, email_of, load_accounts, parse_login
  (POS: 钥匙串槽位与账号仓库)
- agylib.errors::UserFacingError (POS: 面向用户的错误)
- agylib.google_api::Transport, refresh_access_token, 错误类型 (POS: Google 直连)
- agylib.ide_state::IdeLogin, inject_login, signed_in_email, write_keyring_slot,
  write_file_credentials, write_acp_credentials, read_acp_refresh_token (POS: 客户端登录注入)
- agylib.osapi::IS_WINDOWS (POS: 系统适配层)
- agylib.osapi.procs (POS: 进程适配)
- agylib.settings::effective_proxy_url (POS: 代理配置)
[OUTPUT]
- ClientTarget / VALID_TARGETS: 客户端目标类型（classic / ide / acp）
- IdeInstall / locate / locate_acp: 客户端与 IDE 安装位置及版本探测
- classify_process / running_pids / language_server_pids / acp_server_pids: 进程识别
- hot_switch / close / force_close / start: 无感热切号、温和关闭、强制关闭（仅用户要求时）与拉起
- status / all_status: 单个与全部客户端状态
- open_client / open_ide: 按需切换账号并拉起客户端或 IDE
- IdeError: 面向用户的失败
[POS] 客户端与 IDE 控制。统一管理 Antigravity 桌面客户端、Antigravity IDE 与 IDE 插件的探测、
      热切号与拉起。
"""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from agylib.accounts import (
    AccountError,
    AccountStore,
    decode_login,
    email_of,
    load_accounts,
    parse_login,
)
from agylib.errors import UserFacingError
from agylib.google_api import (
    GoogleNetworkError,
    OAuthRefusedError,
    Transport,
    refresh_access_token,
)
from agylib.ide_state import (
    IdeLogin,
    inject_login,
    read_acp_refresh_token,
    signed_in_email,
    write_acp_credentials,
    write_file_credentials,
    write_keyring_slot,
)
from agylib.osapi import IS_WINDOWS, procs
from agylib.settings import effective_proxy_url

ClientTarget = Literal["classic", "ide", "acp"]
VALID_TARGETS: tuple[ClientTarget, ...] = ("classic", "ide", "acp")

_CLOSE_TIMEOUT_SECONDS = 20.0
_HOT_RESPAWN_TIMEOUT_SECONDS = 15.0
_POLL_SECONDS = 0.2
_RESPAWN_POLL_SECONDS = 0.5

_IDE_MARKERS = (
    "antigravity ide",
    "antigravity-ide",
    "antigravity_ide",
    "antigravityide",
    "antigravity.ide",
)
_MANAGER_EXPLICIT = (
    "antigravity-tools",
    "antigravity_tools",
    "antigravitytools",
    "antigravity tools",
    "antigravity-manager",
    "antigravity_manager",
    "antigravitymanager",
    "antigravity manager",
    "antigravity-too",
    "antigravity_too",
    "agy-manager",
    "agy_manager",
)
_HELPER_ARGS = (
    "--type=",
    "node-ipc",
    "nodeipc",
    "max-old-space-size",
    "node_modules",
    "--standalone",
    "--subclient_type",
    "--override_ide_name",
    "language_server",
)
_HELPER_NAMES = (
    "helper",
    "plugin",
    "renderer",
    "gpu",
    "crashpad",
    "utility",
    "audio",
    "sandbox",
    "language_server",
)
_TARGET_LABEL: dict[ClientTarget, str] = {
    "classic": "Antigravity 客户端",
    "ide": "Antigravity IDE",
    "acp": "IDE 插件 (ACP)",
}


class IdeError(UserFacingError):
    pass


# ------------------------------------------------------------------ process classification


def is_ide_name(text: str) -> bool:
    """Whether `text` carries an explicit Antigravity IDE marker (never weak vscode+antigravity)."""
    lower = text.lower()
    return any(marker in lower for marker in _IDE_MARKERS)


def is_manager_process(name: str, exe_path: str, argv0: str = "") -> bool:
    """Whether a process belongs to Antigravity Tools / Manager / Agy Manager itself."""

    def check(value: str) -> bool:
        lower = value.lower()
        if any(pattern in lower for pattern in _MANAGER_EXPLICIT):
            return True
        last = lower.replace("\\", "/").rsplit("/", 1)[-1]
        stem = Path(last).stem
        return ("antigravity" in stem or "agy" in stem) and ("tool" in stem or "manager" in stem)

    return check(name) or check(exe_path) or check(argv0)


def is_helper_process(name: str, exe_path: str, args_str: str) -> bool:
    """Whether a process is a Chromium/Electron helper or language_server subprocess."""
    name_l = name.lower()
    exe_l = exe_path.lower()
    args_l = args_str.lower()
    if any(token in args_l for token in _HELPER_ARGS):
        return True
    if any(token in name_l for token in _HELPER_NAMES):
        return True
    return any(token in exe_l for token in ("crashpad", "helper", "language_server"))


def _chromium_user_data_dir(args_str: str) -> str | None:
    lower = args_str.lower()
    needle = "user-data-dir"
    pos = lower.find(needle)
    if pos < 0:
        return None
    rest = args_str[pos + len(needle) :].lstrip("=: ")
    rest = rest.lstrip('"')
    end = len(rest)
    for sep in ('" --', " --"):
        idx = rest.find(sep)
        if idx >= 0:
            end = min(end, idx)
    value = rest[:end].rstrip('" ')
    return value or None


def classify_process(
    name: str, exe_path: str, argv0: str = "", args_str: str = ""
) -> Literal["manager", "ide", "classic", "unrelated"]:
    """Classify a process into manager / ide / classic / unrelated (mirroring Tools' process.rs)."""
    if is_manager_process(name, exe_path, argv0):
        return "manager"
    name_l, exe_l = name.lower(), exe_path.lower()
    if "antigravity" not in exe_l and "antigravity" not in name_l:
        return "unrelated"
    if is_ide_name(exe_l) or is_ide_name(name_l):
        return "ide"
    udd = _chromium_user_data_dir(args_str)
    if udd and is_ide_name(udd):
        return "ide"
    return "classic"


def _is_language_server_proc(name: str, exe_path: str, args_str: str, target: ClientTarget) -> bool:
    name_l, exe_l, args_l = name.lower(), exe_path.lower(), args_str.lower()
    if "language_server" in name_l or "language_server" in exe_l:
        return True
    # Antigravity IDE 2.6.0+ spawns `agy --hub ...` as its language server hub.
    if target == "ide" and procs.is_program(name_l or exe_l, "agy"):
        return "--hub" in args_l or "antigravity" in args_l
    return False


# ------------------------------------------------------------------ install discovery & version


def _parse_major_version(version: str) -> int | None:
    head = version.strip().split(".", 1)[0]
    return int(head) if head.isdigit() else None


def read_exe_version(exe: Path) -> str:
    """Read executable version string (e.g. '2.34.0'); '' when unavailable."""
    if not IS_WINDOWS or not exe.is_file():
        return ""
    try:
        from agylib.osapi import _win32

        return _win32.file_version(str(exe)) or ""
    except OSError:
        return ""


@dataclass(frozen=True)
class IdeInstall:
    exe: Path
    data_dir: Path
    target: Literal["classic", "ide"] = "classic"
    version: str = ""

    @property
    def state_db(self) -> Path:
        return self.data_dir / "User" / "globalStorage" / "state.vscdb"

    @property
    def is_v2(self) -> bool:
        """True when version >= 2.0.0 (uses OS Keyring + SQLite dual-write)."""
        major = _parse_major_version(self.version)
        return major is not None and major >= 2

    def to_json(self) -> dict[str, str]:
        data = {"exe": str(self.exe), "data_dir": str(self.data_dir), "target": self.target}
        if self.version:
            data["version"] = self.version
        return data


def _read_tools_gui_config(config_path: Path | None = None) -> dict[str, object]:
    path = config_path or (Path.home() / ".antigravity_tools" / "gui_config.json")
    if not path.is_file():
        return {}
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _norm_path(path: Path) -> str:
    try:
        return os.path.normcase(str(path.resolve()))
    except OSError:
        return os.path.normcase(str(path))


def _default_data_dir(target: Literal["classic", "ide"], env: Mapping[str, str]) -> Path:
    roaming = Path(env.get("APPDATA", ""))
    if target == "ide":
        for folder in ("Antigravity IDE", "antigravity-ide", "antigravity_ide"):
            candidate = roaming / folder
            if (candidate / "User" / "globalStorage" / "state.vscdb").is_file():
                return candidate
        return roaming / "Antigravity IDE"
    return roaming / "Antigravity"


def _running_exe_and_data(
    target: Literal["classic", "ide"],
) -> tuple[Path, Path | None] | None:
    try:
        table = procs.table(details=True)
    except OSError:
        return None
    for proc in table.values():
        if not proc.argv:
            continue
        argv0 = proc.argv[0].strip('"')
        name = procs.exe_name(argv0)
        args_str = " ".join(proc.argv[1:])
        if is_helper_process(name, argv0, args_str):
            continue
        if classify_process(name, argv0, argv0, args_str) != target:
            continue
        exe = Path(argv0)
        if exe.is_file():
            udd = _chromium_user_data_dir(args_str)
            return exe, (Path(udd) if udd else None)
    return None


def _candidates(
    target: Literal["classic", "ide"],
    env: Mapping[str, str],
    *,
    tools_config: Path | None = None,
    classic_exe: Path | None = None,
) -> list[tuple[Path, Path]]:
    local = Path(env.get("LOCALAPPDATA", ""))
    program_files = Path(env.get("ProgramFiles", r"C:\Program Files"))
    program_files_x86 = Path(env.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    default_data = _default_data_dir(target, env)

    found: list[tuple[Path, Path]] = []

    if target == "classic":
        env_exe = env.get("AGY_CLIENT_EXE", "").strip()
        env_data = env.get("AGY_CLIENT_DATA_DIR", "").strip()
        # Legacy AGY_IDE_EXE fallback when it does not name an IDE binary.
        if not env_exe:
            legacy_exe = env.get("AGY_IDE_EXE", "").strip()
            if legacy_exe and not is_ide_name(legacy_exe):
                env_exe = legacy_exe
                env_data = env_data or env.get("AGY_IDE_DATA_DIR", "").strip()
        if env_exe:
            found.append((Path(env_exe), Path(env_data) if env_data else default_data))

        cfg = _read_tools_gui_config(tools_config)
        cfg_exe = cfg.get("antigravity_executable")
        if isinstance(cfg_exe, str) and cfg_exe.strip() and not is_ide_name(cfg_exe):
            found.append((Path(cfg_exe.strip()), default_data))

        for folder in ("antigravity", "Antigravity"):
            for root in (local / "Programs", local, program_files, program_files_x86):
                found.append((root / folder / "Antigravity.exe", default_data))
    else:
        env_exe = env.get("AGY_IDE_EXE", "").strip()
        env_data = env.get("AGY_IDE_DATA_DIR", "").strip()
        if env_exe:
            found.append((Path(env_exe), Path(env_data) if env_data else default_data))

        cfg = _read_tools_gui_config(tools_config)
        cfg_ide = cfg.get("antigravity_ide_executable")
        if isinstance(cfg_ide, str) and cfg_ide.strip():
            ide_path = Path(cfg_ide.strip())
            # Ignore gui_config entries that merely duplicate the classic executable.
            same_as_classic = classic_exe is not None and _norm_path(ide_path) == _norm_path(
                classic_exe
            )
            if is_ide_name(cfg_ide) or not same_as_classic:
                found.append((ide_path, default_data))

        for folder in ("Antigravity IDE", "antigravity-ide", "antigravity_ide"):
            for exe_name in (
                "Antigravity IDE.exe",
                "antigravity-ide.exe",
                "antigravity_ide.exe",
                "Antigravity.exe",
            ):
                for root in (local / "Programs", local, program_files, program_files_x86):
                    found.append((root / folder / exe_name, default_data))

    return found


def locate(
    env: Mapping[str, str] | None = None,
    *,
    target: Literal["classic", "ide"] = "classic",
    tools_config: Path | None = None,
    check_running: bool = True,
) -> IdeInstall | None:
    """Locate Antigravity Desktop (`classic`) or Antigravity IDE (`ide`)."""
    environ = env if env is not None else os.environ
    # Check explicit env overrides first (so tests and user overrides always win).
    explicit_key = "AGY_IDE_EXE" if target == "ide" else "AGY_CLIENT_EXE"
    has_explicit_env = bool(environ.get(explicit_key, "").strip()) or (
        target == "classic"
        and bool(environ.get("AGY_IDE_EXE", "").strip())
        and not is_ide_name(environ.get("AGY_IDE_EXE", ""))
    )

    if check_running and not has_explicit_env:
        running = _running_exe_and_data(target)
        if running is not None:
            exe, udd = running
            data_dir = udd or _default_data_dir(target, environ)
            return IdeInstall(exe, data_dir, target=target, version=read_exe_version(exe))

    classic_exe: Path | None = None
    if target == "ide":
        classic_install = locate(
            environ, target="classic", tools_config=tools_config, check_running=check_running
        )
        classic_exe = classic_install.exe if classic_install else None

    for exe, data_dir in _candidates(
        target, environ, tools_config=tools_config, classic_exe=classic_exe
    ):
        if exe.is_file():
            return IdeInstall(exe, data_dir, target=target, version=read_exe_version(exe))
    return None


_CANDIDATE_EXE_TOKENS = ("antigravity", "agy", "language_server", "code")


def _is_candidate_exe(exe: str) -> bool:
    lower = exe.lower()
    return any(token in lower for token in _CANDIDATE_EXE_TOKENS)


def _client_proc_table() -> dict[int, procs.ProcInfo]:
    return procs.table(details=True, name_filter=_is_candidate_exe)


def locate_acp(
    env: Mapping[str, str] | None = None,
    *,
    proc_table: Mapping[int, procs.ProcInfo] | None = None,
) -> Path | None:
    """Locate `~/.gemini/antigravity-acp` when the IDE plugin is present or running."""
    environ = env if env is not None else os.environ
    override = environ.get("AGY_ACP_DIR", "").strip()
    acp_dir = Path(override) if override else (Path.home() / ".gemini" / "antigravity-acp")
    if acp_dir.is_dir() or acp_server_pids(proc_table=proc_table):
        return acp_dir
    return None


# ------------------------------------------------------------------ process control


def _same_file(argv0: str, exe: Path) -> bool:
    return _norm_path(Path(argv0.strip('"'))) == _norm_path(exe)


def running_pids(
    install: IdeInstall, *, proc_table: Mapping[int, procs.ProcInfo] | None = None
) -> list[int]:
    """Top-level main processes of `install` (excluding helpers and other client variants)."""
    table = proc_table if proc_table is not None else _client_proc_table()
    mine: set[int] = set()
    for pid, proc in table.items():
        if not proc.argv:
            continue
        argv0 = proc.argv[0].strip('"')
        name = procs.exe_name(argv0)
        args_str = " ".join(proc.argv[1:])
        if is_helper_process(name, argv0, args_str):
            continue
        if is_manager_process(name, argv0, argv0):
            continue
        if (
            _same_file(argv0, install.exe)
            or classify_process(name, argv0, argv0, args_str) == install.target
        ):
            # Guard against classic matching IDE (or vice versa) if custom paths differ.
            kind = classify_process(name, argv0, argv0, args_str)
            if (
                kind in ("classic", "ide")
                and kind != install.target
                and not _same_file(argv0, install.exe)
            ):
                continue
            mine.add(pid)
    return sorted(pid for pid in mine if table[pid].ppid not in mine)


def language_server_pids(install: IdeInstall) -> list[int]:
    """Descendant `language_server` (or IDE `agy --hub`) subprocesses under `install`."""
    table = procs.table(details=True)
    roots = set(running_pids(install))
    if not roots:
        return []
    children: dict[int, list[int]] = {}
    for pid, proc in table.items():
        children.setdefault(proc.ppid, []).append(pid)

    visited = set(roots)
    frontier = list(roots)
    descendants: list[int] = []
    while frontier:
        nxt: list[int] = []
        for parent in frontier:
            for child in children.get(parent, ()):
                if child not in visited:
                    visited.add(child)
                    descendants.append(child)
                    nxt.append(child)
        frontier = nxt

    found: list[int] = []
    for pid in descendants:
        proc = table.get(pid)
        if not proc or not proc.argv:
            continue
        argv0 = proc.argv[0].strip('"')
        name = procs.exe_name(argv0)
        args_str = " ".join(proc.argv[1:])
        if _is_language_server_proc(name, argv0, args_str, install.target):
            found.append(pid)
    return sorted(found)


def acp_server_pids(
    *, proc_table: Mapping[int, procs.ProcInfo] | None = None
) -> list[int]:
    """Running `agy_acp_server` processes (JetBrains / IDE plugin)."""
    try:
        table = proc_table if proc_table is not None else _client_proc_table()
    except OSError:
        return []
    current = os.getpid()
    found: list[int] = []
    for pid, proc in table.items():
        if pid == current or not proc.argv:
            continue
        argv0 = proc.argv[0].strip('"')
        name = procs.exe_name(argv0)
        args_str = " ".join(proc.argv[1:]).lower()
        if is_manager_process(name, argv0, argv0):
            continue
        if (
            "agy_acp_server" in name
            or "agy_acp_server" in argv0.lower()
            or "agy_acp_server" in args_str
        ):
            found.append(pid)
    return sorted(found)


def _ask_to_quit(pid: int) -> None:
    """Ask politely (WM_CLOSE / SIGTERM), so the client saves its state and may ask about edits."""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            **procs.hidden_window_kwargs(),  # type: ignore[arg-type]
        )
    else:
        procs.kill(pid, force=False)


def close(install: IdeInstall, timeout: float = _CLOSE_TIMEOUT_SECONDS) -> bool:
    """Ask the client to quit politely; False when it is still running afterwards.

    Never force-kills the main window: unsaved edits would be lost.
    """
    for pid in running_pids(install):
        _ask_to_quit(pid)
    deadline = time.monotonic() + timeout
    while running_pids(install):
        if time.monotonic() >= deadline:
            return False
        time.sleep(_POLL_SECONDS)
    return True


def force_close(install: IdeInstall, timeout: float = _CLOSE_TIMEOUT_SECONDS) -> bool:
    """End the client's whole process tree at once; unsaved edits are lost.

    Only for a switch the user explicitly asked to force.
    """
    for pid in running_pids(install):
        procs.kill_tree(pid)
    deadline = time.monotonic() + timeout
    while running_pids(install):
        if time.monotonic() >= deadline:
            return False
        time.sleep(_POLL_SECONDS)
    return True


def hot_switch(
    install: IdeInstall,
    apply_creds: Callable[[], None],
    *,
    wait_seconds: float = _HOT_RESPAWN_TIMEOUT_SECONDS,
) -> bool:
    """Switch account without closing the main window by restarting only `language_server`.

    Order mirrors Antigravity Tools (`integration.rs`):
    1. Apply credentials (Keyring + SQLite + file fallback);
    2. Terminate descendant `language_server` / `agy --hub` subprocesses;
    3. Re-assert credentials (best-effort, in case the dying server flushed stale state);
    4. Wait for the host supervisor to respawn a fresh language server.
    """
    apply_creds()
    ls_pids = language_server_pids(install)
    if not ls_pids:
        return False
    for pid in ls_pids:
        procs.kill(pid, force=True)
    with contextlib.suppress(OSError, sqlite3.Error, AccountError):
        apply_creds()

    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        time.sleep(_RESPAWN_POLL_SECONDS)
        current = language_server_pids(install)
        if any(pid not in ls_pids for pid in current):
            return True
    return False


def start(install: IdeInstall, proxy_url: str | None = None) -> int:
    """Start the client/IDE detached from this process; returns its pid."""
    args = [str(install.exe)]
    if proxy_url:
        args.append(f"--proxy-server={proxy_url}")
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(
        args,
        cwd=str(install.exe.parent),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        close_fds=True,
    )
    return proc.pid


# ------------------------------------------------------------------ status


def _current_email_for(install: IdeInstall, store: AccountStore | None) -> str:
    if install.target == "classic" and install.is_v2 and store is not None:
        with contextlib.suppress(AccountError):
            slot = store.current_email()
            if slot and slot != "unknown":
                return slot
    return signed_in_email(install.state_db)


def _acp_email(acp_dir: Path, store: AccountStore | None, accounts_file: Path | None = None) -> str:
    rt = read_acp_refresh_token(acp_dir)
    if not rt or store is None:
        return ""
    emails = load_accounts(accounts_file) if accounts_file is not None else load_accounts()
    for email in emails:
        raw = store.backup_raw(email)
        if not raw:
            continue
        with contextlib.suppress(AccountError):
            if parse_login(raw).refresh_token == rt:
                return email
    with contextlib.suppress(AccountError):
        slot_raw = store.slot_raw()
        if slot_raw and parse_login(slot_raw).refresh_token == rt:
            return email_of(slot_raw)
    return ""


def status(
    install: IdeInstall | None,
    store: AccountStore | None = None,
    *,
    target: ClientTarget = "classic",
    proc_table: Mapping[int, procs.ProcInfo] | None = None,
) -> dict[str, object]:
    if install is None:
        return {"installed": False, "running": False, "email": "", "target": target}
    return {
        "installed": True,
        **install.to_json(),
        "running": bool(running_pids(install, proc_table=proc_table)),
        "email": _current_email_for(install, store),
    }


def all_status(
    store: AccountStore | None = None,
    *,
    env: Mapping[str, str] | None = None,
    installs: Mapping[str, IdeInstall | None] | None = None,
    acp_dir: Path | None = None,
    accounts_file: Path | None = None,
) -> dict[str, dict[str, object]]:
    """Status of `classic`, `ide`, and `acp` for the accounts snapshot."""
    # Take one filtered process snapshot for all three targets instead of 4 full-system scans.
    proc_table = _client_proc_table()
    classic_install = (
        installs["classic"]
        if installs is not None and "classic" in installs
        else locate(env, target="classic")
    )
    ide_install = (
        installs["ide"] if installs is not None and "ide" in installs else locate(env, target="ide")
    )
    resolved_acp = acp_dir if acp_dir is not None else locate_acp(env, proc_table=proc_table)
    acp_status: dict[str, object] = (
        {
            "installed": True,
            "running": bool(acp_server_pids(proc_table=proc_table)),
            "email": _acp_email(resolved_acp, store, accounts_file),
            "data_dir": str(resolved_acp),
            "target": "acp",
        }
        if resolved_acp is not None
        else {"installed": False, "running": False, "email": "", "target": "acp"}
    )
    return {
        "classic": status(classic_install, store, target="classic", proc_table=proc_table),
        "ide": status(ide_install, store, target="ide", proc_table=proc_table),
        "acp": acp_status,
    }


# ------------------------------------------------------------------ open & switch


def _ide_login(store: AccountStore, email: str, transport: Transport) -> IdeLogin:
    live = store.slot_raw()
    raw = live if live and email_of(live) == email else store.backup_raw(email)
    if not raw:
        raise IdeError(f"没有找到 {email} 保存的登录，请重新添加这个账号")
    token = decode_login(raw).get("token")
    refresh = token.get("refresh_token") if isinstance(token, dict) else None
    try:
        access = refresh_access_token(transport, refresh if isinstance(refresh, str) else "")
    except OAuthRefusedError as exc:
        raise IdeError(f"{email} 的登录已失效，请重新添加这个账号", str(exc)) from exc
    except GoogleNetworkError as exc:
        raise IdeError("连不上 Google，请检查网络或代理设置", str(exc)) from exc
    return IdeLogin(email, access.token, str(refresh), int(access.expires_at), access.id_token)


def _apply_credentials(
    install: IdeInstall,
    store: AccountStore,
    login: IdeLogin,
    gemini_dir: Path | None = None,
) -> None:
    """Apply credentials matching Tools' `apply_account_credentials` (dual/triple write)."""
    is_ide = install.target == "ide"
    use_keyring = is_ide or install.is_v2 or not install.state_db.is_file()

    sqlite_ok = False
    sqlite_err: Exception | None = None
    if install.state_db.is_file():
        try:
            inject_login(install.state_db, login)
            sqlite_ok = True
        except (OSError, sqlite3.Error) as exc:
            sqlite_err = exc
            if is_ide or not use_keyring:
                raise
    elif not use_keyring:
        raise FileNotFoundError(install.state_db)

    keyring_err: Exception | None = None
    if use_keyring:
        try:
            write_keyring_slot(store, login)
        except AccountError as exc:
            keyring_err = exc

    with contextlib.suppress(OSError):
        write_file_credentials(login, gemini_dir)

    if use_keyring and keyring_err is not None and not sqlite_ok:
        raise keyring_err
    if not use_keyring and not sqlite_ok and sqlite_err is not None:
        raise sqlite_err


Step = Callable[[str], None]


def open_client(
    store: AccountStore,
    email: str | None,
    *,
    target: ClientTarget = "classic",
    install: IdeInstall | None = None,
    acp_dir: Path | None = None,
    transport: Transport | None = None,
    on_step: Step | None = None,
    gemini_dir: Path | None = None,
    force: bool = False,
    launch: bool = True,
) -> dict[str, object]:
    """Open or switch `classic` (Desktop), `ide` (Antigravity IDE), or `acp` (IDE plugin).

    With `force`, a client that will not quit politely is ended outright (unsaved edits are
    lost) so the switch still happens. With `launch` off, a client that is not running only
    has its sign-in replaced and is not started; a running one is switched in place or not at
    all (it is never closed and restarted).
    """
    step = on_step or (lambda _message: None)
    proxy = effective_proxy_url()

    if target == "acp":
        if not email:
            raise IdeError("切换 IDE 插件 (ACP) 需要指定一个账号")
        step("refreshing")
        login = _ide_login(store, email, transport or Transport(proxy))
        step("switching")
        try:
            write_acp_credentials(login, acp_dir)
        except OSError as exc:
            raise IdeError("没能写入 IDE 插件 (ACP) 的登录凭据", str(exc)) from exc
        pids = acp_server_pids()
        for pid in pids:
            procs.kill(pid, force=True)
        return {
            "target": "acp",
            "started": False,
            "switched": True,
            "hot_switched": len(pids) > 0,
            "email": email,
            "restarted_servers": len(pids),
        }

    found = install or locate(target=target)
    if found is None:
        label = _TARGET_LABEL[target]
        env_hint = "AGY_IDE_EXE" if target == "ide" else "AGY_CLIENT_EXE"
        raise IdeError(f"没有找到 {label}，请先安装，或设置 {env_hint} 指向可执行文件")

    current = _current_email_for(found, store)
    db_email = signed_in_email(found.state_db)
    needs_switch = bool(
        email and (email != current or (found.state_db.is_file() and email != db_email))
    )
    is_running = bool(running_pids(found))

    if needs_switch and email:
        step("refreshing")
        login = _ide_login(store, email, transport or Transport(proxy))

        def apply_now() -> None:
            _apply_credentials(found, store, login, gemini_dir)

        if is_running:
            step("hot_switching")
            try:
                if hot_switch(found, apply_now):
                    return {
                        "target": target,
                        "started": False,
                        "switched": True,
                        "hot_switched": True,
                        "email": email,
                        "running": True,
                    }
            except FileNotFoundError as exc:
                raise IdeError(
                    f"{_TARGET_LABEL[target]} 还没初始化过，请先手动打开一次", str(exc)
                ) from exc
            except (OSError, sqlite3.Error, AccountError) as exc:
                raise IdeError(
                    f"没能热切换 {_TARGET_LABEL[target]} 的账号，请重试", str(exc)
                ) from exc

            if not launch:
                # Switch-only promises not to restart anything; closing the window could lose work.
                label = _TARGET_LABEL[target]
                raise IdeError(f"{label} 正在运行，无法在不重启的情况下切换，请手动切换或先关闭它")
            step("closing")
            closed = close(found)
            if not closed and force:
                step("force_closing")
                closed = force_close(found)
            if not closed:
                raise IdeError(
                    f"{_TARGET_LABEL[target]} 没有退出（可能有未保存的内容），请保存并退出后再试"
                )
            step("switching")
            try:
                apply_now()
            except FileNotFoundError as exc:
                raise IdeError(
                    f"{_TARGET_LABEL[target]} 还没初始化过，请先手动打开一次", str(exc)
                ) from exc
            except (OSError, sqlite3.Error, AccountError) as exc:
                start(found, proxy)
                raise IdeError(
                    f"没能切换 {_TARGET_LABEL[target]} 的账号，已按原账号重新打开", str(exc)
                ) from exc
        else:
            step("switching")
            try:
                apply_now()
            except FileNotFoundError as exc:
                raise IdeError(
                    f"{_TARGET_LABEL[target]} 还没初始化过，请先手动打开一次", str(exc)
                ) from exc
            except (OSError, sqlite3.Error, AccountError) as exc:
                raise IdeError(f"没能切换 {_TARGET_LABEL[target]} 的账号", str(exc)) from exc
            if not launch:
                return {
                    "target": target,
                    "started": False,
                    "switched": True,
                    "hot_switched": False,
                    "email": email,
                    "running": False,
                }

        step("starting")
        pid = start(found, proxy)
        return {
            "target": target,
            "started": True,
            "switched": True,
            "hot_switched": False,
            "email": email,
            "pid": pid,
        }

    if is_running or not launch:
        return {
            "target": target,
            "started": False,
            "switched": False,
            "hot_switched": False,
            "email": email or current,
            "running": is_running,
        }

    step("starting")
    pid = start(found, proxy)
    return {
        "target": target,
        "started": True,
        "switched": False,
        "hot_switched": False,
        "email": email or current,
        "pid": pid,
    }


def open_ide(
    store: AccountStore,
    email: str | None,
    *,
    install: IdeInstall | None = None,
    transport: Transport | None = None,
    on_step: Step | None = None,
) -> dict[str, object]:
    """Compatibility wrapper forwarding to `open_client`."""
    target: ClientTarget = install.target if install is not None else "classic"
    return open_client(
        store,
        email,
        target=target,
        install=install,
        transport=transport,
        on_step=on_step,
    )
