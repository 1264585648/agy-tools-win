# Account Rotation Design

> Overall Architecture: [ARCHITECTURE.md](../ARCHITECTURE.md) · Module: [agylib](_ARCH.md) · Related Design: [MODEL_CATALOG_SYSTEM.md](MODEL_CATALOG_SYSTEM.md)

## Design Goals

- **Keep work flowing when quota runs out.** `agy` reads its login once at startup and cannot hot-swap credentials in-process. A parent supervisor therefore monitors `agy`, stops it cleanly when quota is exhausted, swaps the Keychain slot to a healthier account, and restarts `agy` on the same conversation ID with a continuation prompt.
- **Never silently switch pinned sessions.** Sessions pinned to a specific account only notify on exhaustion instead of bypassing the user's choice.
- **Never alter `agy`'s own behavior.** Hooks always respond `{}`; whenever signals are ambiguous, treat the session as unsupervised so `agy` runs identically to stock CLI.
- **Always restore the Keychain slot.** Account switching writes another account's backup into the active slot, and every probe or startup path restores the original login on exit (except after an intentional handoff).

## Architecture

```mermaid
flowchart TB
    subgraph app["Desktop App (desktop)"]
        win["Window"] --> rs["Rust sessions<br/>PTY + status file watcher"]
    end
    rs -->|"agy-core launch"| core["cli_core._launch"]
    cli["Terminal agy-auto"] --> auto["cli_auto._launch"]
    core --> sup["Supervisor"]
    auto --> sup
    sup --> agyp["AgyProcess<br/>agy subprocess"]
    agyp -->|"Stop event"| hook["bin/agy-auto-hook"]
    hook -->|"AGY_AUTO_EVENTS file"| tail["EventTail → classify"]
    tail --> sup
    sup -->|"Quota exhausted"| pick["selection.pick_account<br/>live sequential probing"]
    pick --> probe["probe + refresh.probe_token"]
    sup --> store["AccountStore<br/>Keychain slot + cross-process lock"]
    probe --> store
    sup --> status["SessionStatus file"]
    status --> rs
```

## Core Components

| Component | Location | Responsibility |
| --- | --- | --- |
| `AccountStore` | [accounts.py](accounts.py) | Keychain active slot, per-account login backups, and cross-process slot lock |
| `query_usage` / `run_agy` | [probe.py](probe.py) | Runs `agy -p /usage` under the slotted login |
| `AccountQuota` / `parse_usage` | [quota.py](quota.py) | Quota structures and `/usage` report parser |
| `UsageCache` | [usage_cache.py](usage_cache.py) | Per-account probe history, tiered TTL freshness, and stale fallback |
| `retry_delay` | [backoff.py](backoff.py) | Exponential backoff shared by quota probing and model catalog fetching |
| `refresh_stale` | [refresh.py](refresh.py) | Sequential probing of stale quotas (and due model catalogs in the same slot window) |
| `classify` / `EventTail` | [events.py](events.py) | Incremental reading and classification of Stop hook payloads |
| `hooks` | [hooks.py](hooks.py) | Installs and verifies `Stop` and `PreInvocation` hooks |
| `Supervisor` | [supervisor.py](supervisor.py) | Orchestrates session monitoring, account handoff, resumption, and fast-fail circuit breaking |
| `AgyProcess` | [agy_process.py](agy_process.py) | Subprocess spawning, graceful termination, and descendant reaping |
| `pick_account` / `Need` | [selection.py](selection.py) | Selects the next account when quota is exhausted |
| `choose_account` / `Anchor` | [launch.py](launch.py) | Selects starting account and verifies authenticated login from logs |
| `SessionStatus` | [session_status.py](session_status.py) | Writes atomic session state snapshots watched by the desktop shell |

## Technical Details

### Keychain Slot & Locking

- `agy` reads its active login from Keychain service `gemini`, account `antigravity`; per-account backups live in service `gemini-agy-backup` keyed by email. Switching writes a backup into the active slot.
- All slot mutations acquire a cross-process lock (`AccountStore.locked`), which the kernel releases automatically if the holder dies. Interactive callers (launch, switch) queue on the lock; background callers (quota refresh) skip or yield (`contended`) as soon as an interactive caller waits, persisting partial results.
- Probes temporarily load each account into the slot and unconditionally restore the original login when finished.

### Quota Probing & Cache

- `run_agy` runs `agy` inside a private `--gemini_dir` with an `open` stub that intercepts Google OAuth redirects: when a refresh token fails, `agy` attempts to launch a browser and block forever, which the stub immediately translates into `oauth_prompt`. Runs in its own process group with a 25s timeout (`PROBE_TIMEOUT_SECONDS`). Possible outcomes: `exited`, `oauth_prompt`, `timeout`, or `yielded`.
- Quota reports map to four buckets: `gw`, `g5` (Gemini weekly and 5h), and `cw`, `c5` (Claude/GPT weekly and 5h). Groups containing `gemini` belong to `gemini`; all others belong to `claude` (`family_of_group`). Listed models under each group share that family bucket (`members`), while unlisted separate groups display independently (`separate`).
- Session model families are mapped via `selection.family_of`: `gemini` for `gemini*`, `claude` for `claude*` or `gpt*`, otherwise `None`.
- Cache TTL tiers (`usage_cache._lifetime`):
  - Quota (`ok`) & missing credentials (`no_keychain`): 30 minutes (`CACHE_TTL_SECONDS`).
  - Account-level refusals (`ineligible`, `unsupported_region` — `REFUSED_STATUSES`): 24 hours (`REFUSAL_TTL_SECONDS`). Refusals follow the account (region/verification state) rather than transient network conditions; changing proxy region or completing Google verification can be re-tested immediately via forced refresh. When `ineligible` error output includes a Google verification link, `refresh` saves it in `AccountQuota.message` and exposes it via `inventory`'s `verify_url`.
  - Transient failures: 60s (`backoff.RETRY_AFTER_SECONDS`) after the first failure, doubling each consecutive failure up to 30 minutes (`backoff.MAX_RETRY_AFTER_SECONDS`), reset on success.
  - Forced refresh (`refresh --force`, `refresh --force --email <addr>`, `agyq -f`) bypasses TTLs. Single-account refresh passes `retain_accounts` with the full roster so cached quotas and models of other accounts remain intact.
- When a probe fails after a prior success, stale numbers continue to display alongside age and failure reason.
- Accounts already probed by another process after `requested_at` are skipped. Failed probes retry once inline unless multiple accounts were probed and zero reached Google (indicating local network outage).

### Exhaustion Detection

- Only Stop events with `terminationReason == ERROR` are inspected: `RESOURCE_EXHAUSTED (code 429): Individual quota reached` classifies as `QUOTA` (triggers handoff); generic `RESOURCE_EXHAUSTED`, `429`, or `quota` classifies as `SUSPECT` (warns without switching); other errors are ignored.
- Any subsequent completed turn (`IGNORE`) clears the exhausted badge back to running.

### Handoff Flow on Quota Exhaustion

1. **Cooldown** (within 600s of prior abort): log only, do not retry handoff.
2. **Pinned account**: warn user that the pinned account ran dry; never override pinning.
3. **Missing conversation ID**: abort handoff (cannot resume cleanly).
4. **Fast-fail circuit breaker**: exhaustion within 120s (`fast_fail_seconds`) of switching increments a consecutive counter (reset on longer runs); reaching `max(1, pool_size - 1)` aborts rotation to prevent burning through the entire pool in a loop.
5. **Account switch (`_switch`)**: lock & record original slot → select next account → write backup token → stop `agy` → restart with `resume_args` → wait `credential_grace_seconds` (2s) so `agy` reads the new slot.
   - If no eligible account remains: abort, keep current state, restore original slot.
   - Once switched to a new account, the slot intentionally remains on the new account even if resume fails, so manual `agy --conversation=…` commands use the healthy account.

### Account Selection

- Known `refused` accounts are excluded from candidate selection to avoid wasting rotation wait time on accounts Google already rejected.
- Remaining candidates are sorted by last known remaining quota (minimizing unnecessary probes) and verified sequentially; the first candidate meeting `MIN_GOOD_PCT` (20%) is chosen immediately, otherwise the highest non-zero account is picked.
- Score is the minimum remaining percentage across the model's family buckets (or all four buckets when family is unknown). Only accounts whose catalog supports the session model are eligible (see [MODEL_CATALOG_SYSTEM.md](MODEL_CATALOG_SYSTEM.md)).

### Session Startup

- `choose_account` selects the initial account (exact email if pinned, or highest-quota capable pool member if automatic).
- `Anchor` monitors `agy`'s startup log; `wait_authenticated` waits up to 45s (`auth_timeout_seconds`) for `OAuth: authenticated successfully as …`, cancelling if mismatched, then `put_back` restores the original slot.
- On exit or termination, `finally` reaps all `agy` subprocesses and deletes temporary event files.

### Supervision Boundaries

- Terminal `agy-auto`: supervises only when ≥2 pool accounts exist, invocation is an interactive long-lived session, and the active account is not marked manual-only; anything uncertain passes directly to stock `agy`.
- Desktop app: always launched through `agy-core launch`, controlled explicitly via `--account <email|auto>`.

### Hooks

- `hooks.install` registers `agy-auto` hooks in `~/.gemini/config/hooks.json`: `Stop` ([agy-auto-hook](../bin/agy-auto-hook)) appends events to `AGY_AUTO_EVENTS`, and `PreInvocation` ([agy-auto-guard](../bin/agy-auto-guard)) emits a one-time notice in unsupervised terminal sessions. Both always reply `{}`.
- `agy-auto --selftest` exercises real `agy` against `fakecloud` to verify the hook contract. The desktop app surfaces a one-click enable banner whenever hooks are missing or outdated.

### Status File

- `SessionStatus` atomically writes mode (`pinned` or `auto`), model, active account, state (`starting`, `running`, `switching`, `exhausted`, `failed`), conversation ID, and user message; the Rust shell watches this file and emits live events to the UI.

## References

- Tests: [test_supervisor.py](../tests/test_supervisor.py), [test_supervisor_anchor.py](../tests/test_supervisor_anchor.py), [test_supervisor_process.py](../tests/test_supervisor_process.py), [test_selection.py](../tests/test_selection.py), [test_events.py](../tests/test_events.py), [test_usage_cache.py](../tests/test_usage_cache.py), [test_refresh.py](../tests/test_refresh.py), [test_launch.py](../tests/test_launch.py), [test_hooks.py](../tests/test_hooks.py).
- Real-CLI manual verification: [e2e_tui.py](../tests/e2e_tui.py), [e2e_guard.py](../tests/e2e_guard.py).
