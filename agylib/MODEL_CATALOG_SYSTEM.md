# Per-Account Model Catalog Design

> Overall Architecture: [ARCHITECTURE.md](../ARCHITECTURE.md) · Module: [agylib](_ARCH.md) · Related Design: [ACCOUNT_ROTATION_SYSTEM.md](ACCOUNT_ROTATION_SYSTEM.md)

## Design Goals

- **Sessions must match accounts with supported models.** Available models vary by account subscription (for instance, only certain accounts include Gemini 4 Neon/Carbon). `agy` refuses to start on an account that lacks the requested model (`choose_account` in [launch.py](launch.py)), so catalogs are stored per account rather than globally.
- **One consistent rule across all selection points**: initial auto-rotation pick, exhaustion handoff, conversation resume, and desktop New Session / Model pickers.
- **Never block when a catalog is unknown.** Accounts without a recorded catalog are treated as unchecked; UI surfaces distinguish "unknown yet" from "supports nothing".
- **Zero extra Keychain slot acquisitions.** `agy models` runs inside the same locked slot window immediately after quota probing.

## Architecture

```mermaid
flowchart LR
    agy["agy models"] -->|query_models| learn["refresh: _learn_models"]
    learn --> catalog["ModelCatalog<br/>~/.cache/agy-tools/models.json"]
    catalog --> inventory["inventory.snapshot<br/>available_models"]
    catalog --> need["selection: need_of / Need.capable"]
    need --> launch["launch.choose_account"]
    need --> switch["Supervisor._switch"]
    switch --> resume["argv.resume_args --model"]
    inventory --> rust["Rust commands::accounts"]
    rust --> front["Frontend Account.available_models"]
    front --> domain["domain: catalog / modelChoices / quota.autoPick"]
    domain --> ui["NewSessionDialog / ModelField / AccountChoice"]
```

## Core Components

| Component | Location | Responsibility |
| --- | --- | --- |
| `ModelCatalog` / `Listing` / `Model` | [catalog.py](catalog.py) | Per-account model lists, fetch timestamps, and failure backoff persisted to JSON |
| `retry_delay` | [backoff.py](backoff.py) | Exponential retry delay shared across quota probes and catalog refreshes |
| `query_models` | [probe.py](probe.py) | Executes `agy models` under the active Keychain slot |
| `_Run._learn_models` | [refresh.py](refresh.py) | Conditionally fetches models within the same slot lock after quota succeeds |
| `need_of` / `Need` | [selection.py](selection.py) | Encapsulates required model ID and family constraints during handoff |
| `choose_account` | [launch.py](launch.py) | Validates or selects the starting account against model capability |
| `Supervisor._switch` | [supervisor.py](supervisor.py) | Restricts exhaustion handoffs to accounts that offer the active session model |
| `resume_args` | [argv.py](argv.py) | Passes `--model` explicitly on resume since fallback accounts may have different defaults |
| `snapshot` | [inventory.py](inventory.py) | Exposes per-account catalogs to the desktop app |
| Frontend | [desktop/src/domain](../desktop/src/domain/_ARCH.md) | `catalog`, `modelChoices`, and `quota.autoPick` mirror the exact core rules |

## Technical Details

### Fetch Cadence & Failure Handling

- `agy models` prints `id<TAB>Display Name` lines parsed by `parse_models` with a 30s timeout (`MODELS_TIMEOUT_SECONDS`).
- Runs only when quota probing succeeds (`ok`): quota results flush to disk before `_learn_models`, so an interrupted model fetch never drops quota data.
- Catalog TTL is 24 hours (`CATALOG_TTL_SECONDS`). Failures reuse `backoff.retry_delay` (60s → doubling up to 30m, reset on success) and keep the previous catalog intact. Future timestamps (clock skew) trigger a fresh fetch.
- Because retries piggyback on quota probes, backoff prevents a problematic account from re-acquiring the slot on every refresh cycle.
- Even when quota is still fresh, an `ok` account whose catalog is missing or expired is marked due (`_Run.is_due`) for the next refresh.
- Forced quota refresh (`refresh --force`) only bypasses quota TTL, not catalog TTL (since each `agy models` adds extra lock duration per account); catalogs stay at most 24 hours behind.

### Persistence & Concurrency

- Stored in `models.json`: `{"accounts": {<email>: {"at": <epoch>, "models": [{"id", "name"}], "failures": <int>?}}}` (`failures` omitted when zero), written via atomic replace; malformed entries are dropped individually rather than discarding the file.
- Writers hold the Keychain slot lock, merge concurrent updates via `absorb` (keeping newest `at`), and prune removed accounts via `retain`.

### Meaning of "Unknown"

- `ModelCatalog.models(email)` returns `None` when absent or empty.
- `inventory.snapshot` omits `available_models` when unknown; the frontend treats missing `available_models` as unknown rather than empty.

### Constraint Resolution

- `need_of(model_id, catalog, listed_on)`: constrains rotation (`Need.model`) only if at least one listed catalog includes `model_id`; unknown catalogs or unlisted CLI strings impose no extra constraint.
- `Need.capable(accounts, catalog, exclude)`: filters accounts whose catalog includes the constrained model (excluding accounts with unknown catalogs once a model constraint applies).
- Stop event `modelName` carries the raw model ID (fixture: [tests/fixtures/stop_quota_payload.json](../tests/fixtures/stop_quota_payload.json)).

### Behavior Across Scenarios

| Scenario | Rule |
| --- | --- |
| Pinned startup | Fails with `LaunchError` if the target account's known catalog excludes the model; allowed when catalog is unknown |
| Auto-rotation startup | Restricts candidates to pool accounts supporting the model, failing if none qualify; picks highest family quota |
| Handoff on exhaustion | Derives constraint from the exhausted account's catalog and switches via `need.capable(pool, catalog, exclude=exhausted)`; reports an unsupported-model error if none remain |
| Resume | Explicitly passes `resume_args(..., model=need.model_id)` because the new account's default model may differ |
| Desktop UI | `startCandidates`, `modelChoices`, `canStartOn`, and `quota.autoPick(…, modelId)` apply the exact same eligibility and count rules |

### UI Presentation

- Model dropdown lists only models offered by eligible candidates; under auto-rotation, partially supported models show "N accounts only" (or warn when only 1 account offers it, meaning rotation won't switch).
- Mid-conversation account switches fall back to the target account's default model with an explanation when the active model isn't available; unknown catalogs fall back to default selection.
- Unsupported accounts appear disabled with reasons in `AccountChoice`; pinned model stays locked during conversation resume, filtering compatible accounts only.
- Gemini 4 Neon / Gemini 4 Carbon badge checks `available_models` for both Neon and Carbon IDs (ignoring Hydrogen, which all accounts already have); hidden when catalog is unknown.

## References

- Tests: [test_catalog.py](../tests/test_catalog.py), [test_refresh_models.py](../tests/test_refresh_models.py), [test_selection.py](../tests/test_selection.py), [test_launch.py](../tests/test_launch.py), [test_supervisor_models.py](../tests/test_supervisor_models.py); frontend `desktop/src/domain/*.test.ts` and `NewSessionDialog*.test.tsx`.
- Fixtures: [agy_models_standard.txt](../tests/fixtures/agy_models_standard.txt), [agy_models_gemini4.txt](../tests/fixtures/agy_models_gemini4.txt).
