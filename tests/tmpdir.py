"""A TestCase base that gives every test its own scratch directory."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path


class TempDirTestCase(unittest.TestCase):
    tmp: Path

    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.tmp = Path(scratch.name)
