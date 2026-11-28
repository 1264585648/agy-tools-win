"""Installing the command-line tools on Windows: a private copy plus `.cmd` launchers.

macOS links the scripts in bin/ into ~/.local/bin (install.sh). Windows cannot run them
directly, so each command becomes a batch file that starts Python on the script. Batch
files are decoded in whatever code page the console happens to use, so they must hold
ASCII only: the Python core is copied next to the launchers (…\\agy-tools\\app) and found
through `%~dp0`, wherever the source tree lives and whatever characters its path has.

The two hook launchers answer `{}` without starting Python whenever they can, because
agy runs PreInvocation before every model call.

[INPUT]
- agylib.hooks (POS: agy 钩子配置)
- agylib.paths::BIN_INSTALL_DIR, GUARD_BIN, HOOK_BIN (POS: 文件路径常量)
[OUTPUT]
- COMMANDS: 安装的命令名
- python_token / launcher_text / hook_text / guard_text: 生成启动脚本内容（纯 ASCII）
- copy_core: 把 agylib 与 bin 复制到安装目录
- install_launchers: 复制核心并写出全部启动脚本
- main: python -m agylib.install [--with-hook]
[POS] Windows 安装。生成命令行启动脚本与钩子脚本。
"""

from __future__ import annotations

import shutil
import sys
from collections.abc import Sequence
from pathlib import Path

from agylib import hooks
from agylib.paths import BIN_INSTALL_DIR, GUARD_BIN, HOOK_BIN

REPO_ROOT = Path(__file__).resolve().parent.parent
COMMANDS = ("agy-auto", "agy-core", "agyq", "agy-use", "agy-who")
APP_DIR_NAME = "app"
_APP = rf"%~dp0..\{APP_DIR_NAME}\bin"


def python_token(python: Path) -> str:
    """How a launcher starts Python: its full path when ASCII, else `python` from PATH."""
    text = str(python)
    return f'"{text}"' if text.isascii() else "python"


def launcher_text(python: str, script: str) -> str:
    return f'@echo off\r\n{python} "{_APP}\\{script}" %*\r\nexit /b %ERRORLEVEL%\r\n'


def hook_text(python: str) -> str:
    # Fail open: whatever happens, agy gets an empty reply.
    return f'@echo off\r\n{python} "{_APP}\\agy-auto-hook.py" 2>nul || echo {{}}\r\nexit /b 0\r\n'


def guard_text(python: str) -> str:
    # A supervised session and one left alone on purpose need no Python at all.
    return (
        "@echo off\r\n"
        f"if defined {hooks.EVENTS_ENV} goto quiet\r\n"
        f"if defined {hooks.PASSTHROUGH_ENV} goto quiet\r\n"
        f'{python} "{_APP}\\agy-auto" --guard 2>nul || echo {{}}\r\n'
        "exit /b 0\r\n"
        ":quiet\r\n"
        'findstr /r "^" >nul 2>nul\r\n'
        "echo {}\r\n"
        "exit /b 0\r\n"
    )


def _write(path: Path, text: str) -> bool:
    data = text.encode("ascii")
    try:
        if path.read_bytes() == data:
            return False
    except OSError:
        pass
    path.write_bytes(data)
    return True


def copy_core(source_root: Path, app_dir: Path) -> None:
    """Replace `app_dir` with agylib/ and bin/ from `source_root`."""
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.md")
    for part in ("agylib", "bin"):
        target = app_dir / part
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source_root / part, target, ignore=ignore)


def install_launchers(
    bin_dir: Path = BIN_INSTALL_DIR,
    source_root: Path = REPO_ROOT,
    python: Path = Path(sys.executable),
) -> list[Path]:
    """Copy the core and write every launcher into `bin_dir`; returns launchers that changed."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    copy_core(source_root, bin_dir.parent / APP_DIR_NAME)
    py = python_token(python)
    texts = {bin_dir / f"{name}.cmd": launcher_text(py, name) for name in COMMANDS}
    texts[bin_dir / HOOK_BIN.name] = hook_text(py)
    texts[bin_dir / GUARD_BIN.name] = guard_text(py)
    return [path for path, text in texts.items() if _write(path, text)]


def main(argv: Sequence[str]) -> int:
    changed = install_launchers()
    print(f"已安装到 {BIN_INSTALL_DIR.parent}（更新了 {len(changed)} 个启动脚本）")
    if "--with-hook" in argv:
        print("agy 钩子已安装" if hooks.install() else "agy 钩子已是最新")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
