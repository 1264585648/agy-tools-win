"""How long an account is left alone after consecutive failures.

[INPUT] 无项目内依赖
[OUTPUT]
- retry_delay: 连续失败若干次后，距下一次重试的等待秒数
- RETRY_AFTER_SECONDS、MAX_RETRY_AFTER_SECONDS: 首次等待与上限
[POS] 失败退避。额度探测与模型清单获取共用同一条曲线：一次失败说明不了账号本身，所以先快重试；
      持续失败就越等越久，不让一个出问题的账号在每次刷新时都占用钥匙串槽位。
"""

from __future__ import annotations

RETRY_AFTER_SECONDS = 60
MAX_RETRY_AFTER_SECONDS = 1800
# Failure counts are read from files that may be edited by hand; capping the exponent keeps the
# wait a small number whatever the file says.
_MAX_DOUBLINGS = 10


def retry_delay(failures: int) -> int:
    """Seconds to wait after `failures` consecutive failures; each further one doubles the wait."""
    doublings = min(max(failures, 1) - 1, _MAX_DOUBLINGS)
    return min(RETRY_AFTER_SECONDS << doublings, MAX_RETRY_AFTER_SECONDS)
