"""The test package.

The probes run whatever `agylib.probe.AGY_BIN` names, which by default is the user's real agy,
signed in to real accounts. No test may reach it: a probe a test forgot to fake has to fail
loudly instead of quietly running the real thing. Tests of the probe itself point `AGY_BIN`
at a fake.
"""

from pathlib import Path
from unittest import mock

from agylib import probe

# Never stopped: the guard holds for the whole test run.
mock.patch.object(
    probe, "AGY_BIN", Path("/nonexistent/the-real-agy-is-off-limits-to-tests")
).start()
