"""Test suite: `python -m unittest discover -s tests -t .` from the repository root.

Every test is fast (the whole suite runs in seconds) and never touches the real agy,
the real credential slot, or the user's files: stand-ins live under a temp directory.
"""

import os

# The OAuth client secret is otherwise read out of the installed agy binary; tests must not.
os.environ.setdefault("AGY_OAUTH_CLIENT_SECRET", "test-client-secret")
