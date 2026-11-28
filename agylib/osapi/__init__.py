"""Operating-system adapters: everything that differs between Windows and macOS lives here.

Business modules import from `agylib.osapi.*` and never test `sys.platform` themselves.

[INPUT] 无项目内依赖
[OUTPUT]
- IS_WINDOWS: 是否运行在 Windows
- 子模块: credstore（凭据槽位）、filelock（跨进程锁）、procs（进程表与启动）、console（终端复位）、
  notify（桌面通知）、browser（浏览器登录拦截桩）
[POS] 系统适配层。把 Win32 与 POSIX 的差异收口到一处。
"""

from __future__ import annotations

import sys

IS_WINDOWS = sys.platform == "win32"
