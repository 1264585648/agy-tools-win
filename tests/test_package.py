"""Importing the package on an interpreter that is too old says why it cannot work."""

from __future__ import annotations

import importlib
import sys
import unittest
from unittest import mock

import agylib


class VersionGuardTest(unittest.TestCase):
    def test_an_old_interpreter_gets_a_clear_import_error(self) -> None:
        with (
            mock.patch.object(sys, "version_info", (3, 9, 6, "final", 0)),
            self.assertRaisesRegex(ImportError, r"Python 3\.10 or newer"),
        ):
            importlib.reload(agylib)
        importlib.reload(agylib)


if __name__ == "__main__":
    unittest.main()
