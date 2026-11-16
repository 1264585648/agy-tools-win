"""Multi-account tooling for the Antigravity CLI (agy)."""

import sys

_MINIMUM_PYTHON = (3, 10)

# Fail with the reason rather than a TypeError from some module's `X | None`.
if sys.version_info < _MINIMUM_PYTHON:
    needed = ".".join(map(str, _MINIMUM_PYTHON))
    raise ImportError(f"agylib needs Python {needed} or newer, found {sys.version.split()[0]}")
