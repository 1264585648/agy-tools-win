"""Making termination signals run `finally` blocks.

[INPUT] 无项目内依赖
[OUTPUT]
- exit_on_termination: 上下文管理器，信号转为 SystemExit
[POS] 终止信号处理。让 SIGTERM 与 SIGHUP 触发 finally，避免槽位停在被借用的登录上。
"""

from __future__ import annotations

import contextlib
import signal
import threading
from collections.abc import Iterator
from types import FrameType

_TERMINATION_SIGNALS = (signal.SIGTERM, signal.SIGHUP)


@contextlib.contextmanager
def exit_on_termination() -> Iterator[None]:
    """Make SIGTERM and SIGHUP raise SystemExit so `finally` blocks run.

    By default Python ends the process on the spot, which would leave the keychain slot
    holding whichever login was being worked on.
    """
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def stop(signum: int, _frame: FrameType | None) -> None:
        raise SystemExit(128 + signum)

    previous = {sig: signal.signal(sig, stop) for sig in _TERMINATION_SIGNALS}
    try:
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler if handler is not None else signal.SIG_DFL)
