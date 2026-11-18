"""The model list: parsing `agy models` and remembering the answer."""

from __future__ import annotations

import subprocess
import sys
import time
import unittest
from unittest import mock

from agylib import models
from agylib.accounts import AccountStore
from agylib.models import CACHE_TTL_SECONDS, Model
from tests.support import FIXTURES, FakeKeychain
from tests.tmpdir import TempDirTestCase

OUTPUT = "gemini-3.8-flash-high\tGemini 3.8 Flash (High)\nclaude-sonnet-4-6\tClaude Sonnet 4.6\n"
LISTED = [
    Model("gemini-3.8-flash-high", "Gemini 3.8 Flash (High)"),
    Model("claude-sonnet-4-6", "Claude Sonnet 4.6"),
]


class ParseModelsTest(unittest.TestCase):
    def test_reads_id_and_display_name(self) -> None:
        self.assertEqual(models.parse_models(OUTPUT), LISTED)

    def test_lines_without_both_columns_are_skipped(self) -> None:
        self.assertEqual(models.parse_models("\nlonely-id\n\t\nid\tName\n"), [Model("id", "Name")])


class ListModelsTest(TempDirTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.cache = self.tmp / "models.json"
        self.store = AccountStore(FakeKeychain(), self.tmp / "slot.lock")

    def list_with(self, answers: list[Model]) -> tuple[list[Model], mock.MagicMock]:
        with mock.patch.object(models, "_ask_agy", return_value=answers) as ask:
            return models.list_models(self.store, self.cache), ask

    def test_the_first_call_asks_agy_and_remembers_the_answer(self) -> None:
        listed, ask = self.list_with(LISTED)
        self.assertEqual((listed, ask.call_count), (LISTED, 1))
        listed, ask = self.list_with([])
        self.assertEqual((listed, ask.call_count), (LISTED, 0))

    def test_an_old_copy_is_refreshed(self) -> None:
        self.list_with(LISTED)
        later = time.time() + CACHE_TTL_SECONDS + 1
        newer = [Model("x", "X")]
        with mock.patch("agylib.models.time.time", return_value=later):
            listed, ask = self.list_with(newer)
        self.assertEqual((listed, ask.call_count), (newer, 1))

    def test_an_old_copy_beats_an_empty_answer(self) -> None:
        self.list_with(LISTED)
        later = time.time() + CACHE_TTL_SECONDS + 1
        with mock.patch("agylib.models.time.time", return_value=later):
            listed, _ = self.list_with([])
        self.assertEqual(listed, LISTED)

    def test_nothing_known_gives_an_empty_list(self) -> None:
        self.assertEqual(self.list_with([])[0], [])

    def test_a_damaged_cache_file_is_ignored(self) -> None:
        self.cache.write_text("{not json", encoding="utf-8")
        self.assertEqual(self.list_with(LISTED)[0], LISTED)


class EntryPointTest(unittest.TestCase):
    def test_the_script_starts_and_explains_itself(self) -> None:
        script = FIXTURES.parent.parent / "bin" / "agy-core"
        done = subprocess.run(
            [sys.executable, str(script), "--help"], capture_output=True, text=True, check=False
        )
        self.assertEqual(done.returncode, 0)
        for command in ("accounts", "refresh", "add-account", "launch", "rotation"):
            self.assertIn(command, done.stdout)


if __name__ == "__main__":
    unittest.main()
