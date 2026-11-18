"""The models agy offers, asked of agy itself and remembered between runs.

The list does not depend on the account (all accounts answer alike), so one shared copy is
enough; it is refreshed at most once a day.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from agylib.accounts import AccountStore
from agylib.paths import AGY_BIN, MODELS_CACHE, QUOTA_GEMINI_DIR
from agylib.probe import prepare_quota_dir

CACHE_TTL_SECONDS = 24 * 3600
_FETCH_TIMEOUT_SECONDS = 45


@dataclass(frozen=True)
class Model:
    id: str
    name: str


def parse_models(output: str) -> list[Model]:
    """Models from `agy models`: one `id<TAB>display name` per line."""
    models: list[Model] = []
    for line in output.splitlines():
        model_id, _, name = line.partition("\t")
        if model_id.strip() and name.strip():
            models.append(Model(model_id.strip(), name.strip()))
    return models


def _load(path: Path) -> tuple[float, list[Model]] | None:
    try:
        content: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(content, dict) or not isinstance(content.get("at"), int | float):
        return None
    items = content.get("models")
    if not isinstance(items, list):
        return None
    models = [
        Model(item["id"], item["name"])
        for item in items
        if isinstance(item, dict)
        and isinstance(item.get("id"), str)
        and isinstance(item.get("name"), str)
    ]
    return float(content["at"]), models


def _save(path: Path, models: list[Model], at: float) -> None:
    payload = {"at": at, "models": [{"id": m.id, "name": m.name} for m in models]}
    with contextlib.suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True)
        staged = path.with_suffix(".tmp")
        staged.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        staged.replace(path)


def _ask_agy(store: AccountStore) -> list[Model]:
    """Run `agy models` for whichever account is in the slot.

    agy may refresh its token and store it in the slot while doing so, so the run takes the
    slot lock like every other start of agy.
    """
    prepare_quota_dir()
    command = [str(AGY_BIN), "--gemini_dir", str(QUOTA_GEMINI_DIR), "models"]
    with store.locked(background=True):
        try:
            proc = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=_FETCH_TIMEOUT_SECONDS,
                stdin=subprocess.DEVNULL,
                env={**os.environ, "TERM": "dumb"},
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return []
    return parse_models(proc.stdout) if proc.returncode == 0 else []


def list_models(store: AccountStore, path: Path = MODELS_CACHE) -> list[Model]:
    """Fresh from the cache, else from agy; an older copy still beats an empty answer."""
    cached = _load(path)
    if cached is not None and time.time() - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]
    fetched = _ask_agy(store)
    if fetched:
        _save(path, fetched, time.time())
        return fetched
    return cached[1] if cached is not None else []
