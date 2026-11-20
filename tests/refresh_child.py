"""Child process of the termination tests: a refresh whose first probe never finishes.

usage: python -m tests.refresh_child <dir> <fake-query|fake-agy>

The keychain lives in <dir>/keychain.json. With `fake-query` the probe itself is stuck and
<dir>/probing appears once it starts; with `fake-agy` the real probe runs against the scripted
agy of tests/fake_usage_agy.py, which hangs and leaves its record in <dir>/record.json.
"""

from __future__ import annotations

import contextlib
import os
import sys
import time
from pathlib import Path
from unittest import mock

from agylib import probe, refresh
from agylib.accounts import AccountStore
from agylib.probe import AbortCheck, AgyResult
from tests.support import ACCOUNTS, FAKE_USAGE_AGY, FileKeychain


def main() -> None:
    tmp, mode = Path(sys.argv[1]), sys.argv[2]
    store = AccountStore(FileKeychain(tmp / "keychain.json"), tmp / "slot.lock")

    def stuck(abort: AbortCheck | None = None) -> AgyResult:
        (tmp / "probing").touch()
        time.sleep(60)
        return AgyResult(0, "", "")

    with contextlib.ExitStack() as stack:
        if mode == "fake-query":
            stack.enter_context(mock.patch.object(refresh, "query_usage", side_effect=stuck))
        else:
            stack.enter_context(
                mock.patch.dict(
                    os.environ,
                    {
                        "FAKE_USAGE_MODE": "hang",
                        "FAKE_USAGE_HELPER": "1",
                        "FAKE_USAGE_RECORD": str(tmp / "record.json"),
                    },
                )
            )
            for name, value in (
                ("AGY_BIN", FAKE_USAGE_AGY),
                ("QUOTA_GEMINI_DIR", tmp / "gemini"),
                ("REAL_GEMINI_DIR", tmp / "real-gemini"),
                ("PROBE_BIN_DIR", tmp / "bin"),
            ):
                stack.enter_context(mock.patch.object(probe, name, value))
        refresh.refresh_stale(
            store,
            ACCOUNTS,
            cache_path=tmp / "cache.json",
            catalog_path=tmp / "models.json",
        )


if __name__ == "__main__":
    main()
