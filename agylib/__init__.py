"""Multi-account tooling for the Antigravity CLI (agy).

[INPUT] 无项目内依赖
[OUTPUT]
- 版本守卫：解释器低于 3.10 时抛出带原因的 ImportError
[POS] 包入口。导入时检查 Python 版本，过旧则明确说出原因。
"""

import sys

_MINIMUM_PYTHON = (3, 10)

# Fail with the reason rather than a TypeError from some module's `X | None`.
if sys.version_info < _MINIMUM_PYTHON:
    needed = ".".join(map(str, _MINIMUM_PYTHON))
    raise ImportError(f"agylib needs Python {needed} or newer, found {sys.version.split()[0]}")
