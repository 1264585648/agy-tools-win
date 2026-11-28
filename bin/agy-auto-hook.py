#!/usr/bin/env python3
"""agy Stop hook (Windows): hand the event payload to the supervising agy-auto, if any.

Mirrors bin/agy-auto-hook (POSIX sh). Always answers `{}` so agy's own behaviour is
never altered, and never fails.

[INPUT] 无项目内依赖
[OUTPUT]
- 向 AGY_AUTO_EVENTS 文件追加一行事件；标准输出恒为 {}
[POS] Stop 钩子脚本（Windows）。把事件载荷交给启动该 agy 的监管器。
"""

import contextlib
import os
import sys
from pathlib import Path


def main() -> int:
    payload = sys.stdin.buffer.read()
    target = os.environ.get("AGY_AUTO_EVENTS", "")
    if target:
        line = payload.replace(b"\r", b" ").replace(b"\n", b" ").strip() + b"\n"
        with contextlib.suppress(OSError), Path(target).open("ab") as events:
            events.write(line)
    sys.stdout.write("{}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
