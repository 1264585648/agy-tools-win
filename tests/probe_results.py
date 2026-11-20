"""How `agy /usage` can end, as the quota tests see it."""

from __future__ import annotations

from agylib.probe import UsageResult
from tests.support import FIXTURES

REAL_USAGE = (FIXTURES / "usage_real.json").read_text(encoding="utf-8")
GOOD = UsageResult(0, REAL_USAGE, "")
LOGIN_PROMPT = UsageResult(-1, "", "login failed", "oauth_prompt")
TIMED_OUT = UsageResult(-1, "", "timed out", "timeout")
# What agy prints when Google refuses the account's location; it also says "not eligible".
LOCATION_REFUSAL = UsageResult(
    1,
    "",
    "Eligibility check failed: Your current account is not eligible for Antigravity, "
    "because it is not currently available in your location.",
)
