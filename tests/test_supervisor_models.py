"""Switching with per-account model lists: a session only moves to an account with its model."""

from __future__ import annotations

import unittest
from unittest import mock

from agylib.catalog import Model, ModelCatalog
from agylib.selection import Choice
from tests.scenario import RESUME, Scenario, quota_event
from tests.support import ACCOUNTS

A, B, C = ACCOUNTS
NEON = Model("gemini-4-neon-high", "Gemini 4 Neon (High)")
FLASH = Model("gemini-3.8-flash-high", "Gemini 3.8 Flash (High)")


def catalog_of(**lists: list[Model]) -> ModelCatalog:
    """A catalog in which the account named `a`, `b`, ... lists the given models."""
    catalog = ModelCatalog()
    for name, models in lists.items():
        catalog.record(f"{name}@x.com", models, 0.0)
    return catalog


def on_neon(after: float = 0.1) -> dict[str, object]:
    return quota_event(after, model_name=NEON.id)


class ModelAwareSwitchTest(unittest.TestCase):
    def test_only_accounts_that_list_the_model_are_offered_to_the_picker(self) -> None:
        catalog = catalog_of(a=[NEON, FLASH], b=[FLASH], c=[NEON, FLASH])
        s = Scenario(
            self,
            [{"events": [on_neon()]}, {"exit_after": 0.2}],
            [Choice(C, 80)],
            catalog=lambda: catalog,
        )
        s.run(["--model", NEON.id])
        self.assertEqual(s.pick_pools, [[C]])
        first, second = s.launches()
        self.assertEqual(second["argv"], ["--model", NEON.id, *RESUME])
        self.assertEqual((first["slot"], second["slot"]), (A, C))

    def test_the_resumed_session_names_its_model_even_when_it_ran_on_the_default(self) -> None:
        catalog = catalog_of(a=[NEON], b=[NEON])
        s = Scenario(
            self,
            [{"events": [on_neon()]}, {"exit_after": 0.2}],
            [Choice(B, 80)],
            catalog=lambda: catalog,
        )
        s.run()
        first, second = s.launches()
        self.assertEqual((first["argv"], second["argv"]), ([], ["--model", NEON.id, *RESUME]))

    def test_when_nobody_else_lists_the_model_the_session_stays_where_it_is(self) -> None:
        catalog = catalog_of(a=[NEON, FLASH], b=[FLASH], c=[FLASH])
        s = Scenario(
            self,
            [{"events": [on_neon()], "exit_after": 0.8, "exit_code": 7}],
            [Choice(B, 90)],
            catalog=lambda: catalog,
        )
        before = s.slot_raw()
        code, err = s.run()
        self.assertEqual((code, len(s.launches()), s.pick_calls), (7, 1, []))
        self.assertEqual(s.slot_raw(), before)
        self.assertEqual(len(s.alerts), 1)
        self.assertIn("没有其它账号支持 Gemini 4 Neon (High)", s.alerts[0])
        self.assertIn("没有其它账号支持", err)

    def test_a_model_the_exhausted_account_does_not_list_leaves_switching_as_before(self) -> None:
        catalog = catalog_of(a=[FLASH], b=[FLASH], c=[FLASH])
        s = Scenario(
            self,
            [{"events": [on_neon()]}, {"exit_after": 0.2}],
            [Choice(B, 90)],
            catalog=lambda: catalog,
        )
        s.run()
        self.assertEqual(s.pick_pools, [[B, C]])
        self.assertEqual(s.launches()[1]["argv"], RESUME)

    def test_with_no_lists_known_every_other_account_is_a_candidate(self) -> None:
        s = Scenario(self, [{"events": [on_neon()]}, {"exit_after": 0.2}], [Choice(B, 90)])
        s.run()
        self.assertEqual(s.pick_pools, [[B, C]])
        self.assertEqual(s.launches()[1]["argv"], RESUME)

    def test_the_lists_are_read_again_at_every_switch(self) -> None:
        everyone = catalog_of(a=[NEON], b=[NEON], c=[NEON])
        later = catalog_of(a=[NEON], b=[NEON], c=[FLASH])
        read = mock.Mock(side_effect=[everyone, later])
        s = Scenario(
            self,
            [{"events": [on_neon()]}, {"events": [on_neon()]}, {"exit_after": 0.2}],
            [Choice(B, 90), Choice(A, 90)],
            catalog=read,
        )
        s.run()
        self.assertEqual(s.pick_pools, [[B, C], [A]])
        self.assertEqual(read.call_count, 2)


if __name__ == "__main__":
    unittest.main()
