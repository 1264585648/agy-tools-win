"""Model lists come from the usage probe's relay; `agy models` runs only as a fallback."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from agylib import refresh
from agylib.accounts import BACKUP_SERVICE, SLOT_ACCOUNT, SLOT_SERVICE, AccountStore
from agylib.catalog import Model, ModelCatalog
from agylib.cloud_relay import CloudMeta, parse_agent_models
from agylib.osapi.credstore import MemoryKeychain
from agylib.probe import AgyResult
from tests.helpers import make_login, temp_dir

PAYLOAD = {
    "agentModelSorts": [
        {"groups": [{"modelIds": ["neon-high", "flash-low"]}, {"modelIds": ["neon-high"]}]},
        {"groups": [{"modelIds": ["unnamed"]}]},
    ],
    "models": {
        "neon-high": {"displayName": "Neon (High)", "tagTitle": "New"},
        "flash-low": {"displayName": "Flash (Low)"},
        "hidden-one": {"displayName": "Not offered"},
        "unnamed": {},
    },
}

USAGE = json.dumps(
    {
        "command": {
            "data": {
                "groups": [
                    {
                        "name": "Gemini Models",
                        "buckets": [{"window": "weekly", "remaining_fraction": 0.8}],
                    }
                ]
            }
        }
    }
)


class AgentModelsTest(unittest.TestCase):
    def test_follows_agys_own_list_in_order_without_repeats(self) -> None:
        expected = (("neon-high", "Neon (High)"), ("flash-low", "Flash (Low)"))
        self.assertEqual(parse_agent_models(PAYLOAD), expected)

    def test_anything_else_gives_nothing(self) -> None:
        self.assertEqual(parse_agent_models({"models": {}}), ())
        self.assertEqual(parse_agent_models([]), ())

    def test_meta_becomes_catalog_models_with_tags(self) -> None:
        meta = CloudMeta(model_tags={"neon-high": "New"}, agent_models=parse_agent_models(PAYLOAD))
        self.assertEqual(
            refresh.models_from_meta(meta),
            [Model("neon-high", "Neon (High)", "New"), Model("flash-low", "Flash (Low)")],
        )
        self.assertIsNone(refresh.models_from_meta(CloudMeta()))


class RefreshLaunchesTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = temp_dir(self)
        keychain = MemoryKeychain(
            {
                (SLOT_SERVICE, SLOT_ACCOUNT): make_login("a@x.com"),
                (BACKUP_SERVICE, "b@x.com"): make_login("b@x.com"),
            }
        )
        self.store = AccountStore(keychain, tmp / "slot.lock")
        self.cache_path, self.catalog_path = tmp / "quota.json", tmp / "models.json"

    def _refresh(self, meta: CloudMeta) -> mock.Mock:
        usage = AgyResult(0, USAGE, "", "exited", meta)
        models = mock.Mock(return_value=AgyResult(0, "slow-id\tSlow model\n", "", "exited"))
        with (
            mock.patch.object(refresh, "query_usage", return_value=usage),
            mock.patch.object(refresh, "query_models", models),
        ):
            refresh.refresh_stale(
                self.store,
                ["a@x.com", "b@x.com"],
                force=True,
                cache_path=self.cache_path,
                catalog_path=self.catalog_path,
            )
        return models

    def test_models_seen_during_the_usage_probe_need_no_second_agy_run(self) -> None:
        meta = CloudMeta(default_model="neon-high", agent_models=parse_agent_models(PAYLOAD))
        models = self._refresh(meta)
        models.assert_not_called()
        catalog = ModelCatalog.load(self.catalog_path)
        listed = catalog.models("b@x.com") or ()
        self.assertEqual([model.id for model in listed], ["neon-high", "flash-low"])
        self.assertEqual(catalog.default_model("b@x.com"), "neon-high")

    def test_without_them_agy_models_still_runs(self) -> None:
        models = self._refresh(CloudMeta())
        self.assertEqual(models.call_count, 2)
        listed = ModelCatalog.load(self.catalog_path).models("a@x.com") or ()
        self.assertEqual([model.id for model in listed], ["slow-id"])


if __name__ == "__main__":
    unittest.main()
