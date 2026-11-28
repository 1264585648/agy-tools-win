"""A stand-in for the program agy opens the browser with, put first on agy's PATH.

When agy cannot refresh its token it falls back to a browser sign-in and waits for it
indefinitely. The stand-in keeps the browser shut and writes the sign-in URL to the file
named by MARKER_ENV, which turns the fallback into an instant, observable signal.

agy opens URLs with `open` on macOS and `rundll32 url.dll,FileProtocolHandler <url>` on
Windows. A batch file cannot stand in for rundll32 safely (cmd.exe would interpret the
`&` and `%` in the URL), so on Windows the stand-in is a tiny .exe compiled once with the
C# compiler that ships with every Windows (.NET Framework 4).

[INPUT]
- agylib.osapi::IS_WINDOWS (POS: 系统适配层)
[OUTPUT]
- MARKER_ENV: 记录登录链接的文件路径所在的环境变量
- install_stub: 准备拦截桩所在目录；无法准备时返回 None
- stub_env: 给子进程的 PATH 与标记文件环境
- read_marker: 读出被拦截的登录链接
[POS] 浏览器登录拦截桩。探测额度时阻止 agy 弹出浏览器，并把登录链接交给调用方。
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path

from agylib.osapi import IS_WINDOWS

MARKER_ENV = "AGYQ_OAUTH_MARKER"
SIGN_IN_HOST = "accounts.google.com"

_MAC_STUB = f"""#!/bin/sh
case "$*" in
  *{SIGN_IN_HOST}*) printf '%s' "$*" > "${MARKER_ENV}" ;;
esac
exit 0
"""

_WIN_STUB_SOURCE = f"""
using System;
using System.IO;
static class AgyBrowserStub {{
    static int Main(string[] args) {{
        string marker = Environment.GetEnvironmentVariable("{MARKER_ENV}");
        foreach (string arg in args) {{
            if (arg.IndexOf("{SIGN_IN_HOST}", StringComparison.OrdinalIgnoreCase) < 0) continue;
            if (!String.IsNullOrEmpty(marker)) {{
                try {{ File.WriteAllText(marker, arg); }} catch (Exception) {{ }}
            }}
            break;
        }}
        return 0;
    }}
}}
"""
_WIN_STUB_NAME = "rundll32.exe"
_COMPILE_TIMEOUT_SECONDS = 60


def _source_tag() -> str:
    return hashlib.sha256(_WIN_STUB_SOURCE.encode()).hexdigest()[:16]


def _find_csc() -> Path | None:
    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    for framework in ("Framework64", "Framework"):
        candidate = windir / "Microsoft.NET" / framework / "v4.0.30319" / "csc.exe"
        if candidate.is_file():
            return candidate
    return None


def _install_windows(directory: Path) -> Path | None:
    stub = directory / _WIN_STUB_NAME
    tag_file = directory / "rundll32.tag"
    with contextlib.suppress(OSError):
        if stub.is_file() and tag_file.read_text(encoding="utf-8") == _source_tag():
            return directory
    csc = _find_csc()
    if csc is None:
        return None
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="agy-stub-") as scratch:
        source = Path(scratch) / "stub.cs"
        built = Path(scratch) / _WIN_STUB_NAME
        source.write_text(_WIN_STUB_SOURCE, encoding="utf-8")
        try:
            subprocess.run(
                [str(csc), "/nologo", "/target:winexe", "/optimize+", f"/out:{built}", str(source)],
                capture_output=True,
                timeout=_COMPILE_TIMEOUT_SECONDS,
                check=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            built.replace(stub)
        except (OSError, subprocess.SubprocessError):
            # Another process may be running the current stub; it stays usable if present.
            return directory if stub.is_file() else None
    tag_file.write_text(_source_tag(), encoding="utf-8")
    return directory


def _install_mac(directory: Path) -> Path:
    stub = directory / "open"
    with contextlib.suppress(OSError):
        if stub.read_text(encoding="utf-8") == _MAC_STUB and os.access(stub, os.X_OK):
            return directory
    directory.mkdir(parents=True, exist_ok=True)
    # Replace atomically: another probe may be about to run the stub.
    staged = stub.with_name(f"open.{os.getpid()}.tmp")
    staged.write_text(_MAC_STUB, encoding="utf-8")
    staged.chmod(0o755)
    staged.replace(stub)
    return directory


def install_stub(directory: Path) -> Path | None:
    """Directory holding the stand-in, (re)built when missing or out of date.

    None when no stand-in can be built; agy may then open a real browser.
    """
    return _install_windows(directory) if IS_WINDOWS else _install_mac(directory)


def stub_env(base: Mapping[str, str], stub_dir: Path | None, marker: Path) -> dict[str, str]:
    env = {**base, MARKER_ENV: str(marker)}
    if stub_dir is not None:
        env["PATH"] = os.pathsep.join([str(stub_dir), base.get("PATH", "")])
    return env


def read_marker(marker: Path) -> str | None:
    """The intercepted sign-in URL; "" when the stub fired without one; None if it did not."""
    try:
        return marker.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    except OSError:
        return ""
