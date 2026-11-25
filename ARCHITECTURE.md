# agy Manager — System Architecture

## Architecture Overview

`agy Manager` (`agy-tools`) lets a single user operate multiple Google accounts with the Antigravity CLI (`agy`): when the active account runs out of quota, it automatically switches accounts and resumes the conversation, while also allowing sessions to be pinned to a specific account or model. It consists of three layers:

- **Desktop App** (`desktop`): A React frontend communicates with a Rust shell via Tauri commands and events; the shell launches the Python core inside a PTY, so the terminal in each window is literally `agy` itself.
- **Python Core** (`agylib`, entrypoints in `bin`): Account & quota management, per-account model catalogs, session supervision and account switching, and hooks — using only the Python standard library.
- **Official `agy` CLI & macOS Keychain**: `agy` reads its active login from a single macOS Keychain slot on startup; switching accounts simply swaps another account's saved Keychain backup into that slot.

The exact same core also backs the standalone CLI commands: `agy-auto` (session supervisor), `agyq` (quota matrix overview), `agy-who`, and `agy-use` (inspect and switch the active login).

```mermaid
flowchart TB
    subgraph desktop["desktop Desktop App"]
        front["src Frontend<br/>React + zustand + xterm"]
        shell["src-tauri Shell<br/>Windows / Menu / Terminal Sessions"]
        front <-->|"Tauri commands & events"| shell
    end
    shell -->|"agy-core commands<br/>JSON / JSONL events / PTY"| core["agylib Python Core"]
    term["Terminal CLI: agy-auto / agyq / agy-who / agy-use"] --> core
    core --> slot["macOS Keychain slot & account backups"]
    core --> agy["agy process"]
    agy -->|"Stop / PreInvocation hooks"| hook["bin hook scripts"]
    hook --> core
    core --> state["~/.cache/agy-tools<br/>Quota cache / Model catalog / Session status / Logs"]
```

## Module Navigation

| Module | Responsibility | Doc |
| --- | --- | --- |
| `agylib` | Python core | [_ARCH.md](agylib/_ARCH.md); designs: [MODEL_CATALOG_SYSTEM.md](agylib/MODEL_CATALOG_SYSTEM.md), [ACCOUNT_ROTATION_SYSTEM.md](agylib/ACCOUNT_ROTATION_SYSTEM.md) |
| `bin` | CLI entrypoints and two `agy` hook scripts | [_ARCH.md](bin/_ARCH.md) |
| `tests` | Python tests, fixtures, and golden files | [_ARCH.md](tests/_ARCH.md) |
| `desktop` | Desktop app build & lint configuration | [_ARCH.md](desktop/_ARCH.md) |
| `desktop/src` | Frontend | [_ARCH.md](desktop/src/_ARCH.md) |
| `desktop/src/domain` | Pure domain rules (quotas, model catalogs, sessions, formatting) | [_ARCH.md](desktop/src/domain/_ARCH.md) |
| `desktop/src/state` | Zustand stores, user commands, backend wiring, local preferences | [_ARCH.md](desktop/src/state/_ARCH.md) |
| `desktop/src/bridge` | Frontend-to-backend bridge interface, Tauri & mock implementations | [_ARCH.md](desktop/src/bridge/_ARCH.md) |
| `desktop/src/components` | UI components (`dialogs` modals, `ui` shared primitives) | [_ARCH.md](desktop/src/components/_ARCH.md) |
| `desktop/src/terminal` | Managed xterm terminal layer | [_ARCH.md](desktop/src/terminal/_ARCH.md) |
| `desktop-tauri` (`desktop/src-tauri`) | Rust shell | [_ARCH.md](desktop/src-tauri/_ARCH.md) |

## Key Data Flows

- **Account Inventory**: Window → `bridge.accounts` → Rust `commands::accounts` → `agy-core accounts` → `inventory.snapshot` (email, rotation membership, subscription tier, region code, default model, quota, available models, plus Google `verify_url` when `ineligible`) → Frontend `Account`.
- **Quota Refresh**: `bridge.startRefresh(force, email?)` → Rust `stream` runs `agy-core refresh [--email]` forwarding JSONL progress lines as events → Frontend `accounts.handleRefresh`. The core supports full or single-account probing (passing `retain_accounts` to preserve cached quotas/models for other accounts) while passively collecting tier, region code, and model tags via `cloud_relay`; results are flushed per account and single-account refresh spinners stay scoped to the target card.
- **Sessions**: `bridge.createSession` → Rust `sessions` spawns `agy-core launch` inside a PTY → the core chooses the starting account, confirms login, and runs `agy` under supervision; raw terminal bytes stream over a Tauri channel straight to xterm, while session status changes are written atomically to a state file watched by the shell.
- **Quota Exhaustion**: `agy`'s Stop hook forwards event payloads to the supervisor; the supervisor selects the next eligible account, swaps the Keychain slot, and restarts `agy` with the same `--conversation=<id>`. Details in [ACCOUNT_ROTATION_SYSTEM.md](agylib/ACCOUNT_ROTATION_SYSTEM.md); account/model compatibility in [MODEL_CATALOG_SYSTEM.md](agylib/MODEL_CATALOG_SYSTEM.md).
- **Add Account**: `bridge.startAddAccount` → `agy-core add-account` drives `agy`'s built-in Google OAuth login; auth URLs and outcomes arrive as events, and auth codes go back via `submitAuthCode`.

## Data & Files

| Location | Contents | Owner |
| --- | --- | --- |
| Keychain slot (service `gemini`, account `antigravity`) & backups (service `gemini-agy-backup`) | Current active login and per-account encrypted backups | `agylib.accounts` |
| `~/Library/Application Support/sparkle/` | Account roster, manual-only list, private gemini config dir for probes | `agylib.roster`, `agylib.probe` |
| `~/.cache/agy-tools/` | Quota cache, model catalog, slot lock, slot owner record, event files, launch logs, journal, hook verification record, unguarded reminder marker, probe stubs | `agylib` |
| `~/.cache/agy-tools/app/` | Per-session status JSON files | `agylib.session_status`, Rust shell `status` |
| `~/.gemini/config/hooks.json` | `agy` hook config (`agy-auto` entry) | `agylib.hooks` |
| WebView `localStorage` (prefix `agy.`) | Last launch selections, account colors, sidebar width, account collapse/compact flags, terminal theme & font size | Frontend `state/prefs` |

## Core Dependencies

- Runtime: macOS, Python 3.10+, official `agy` (`~/.local/bin/agy`), system `security` CLI (Keychain access).
- Python core: Python standard library only.
- Rust shell: Tauri 2 (dialog & opener plugins), `portable-pty`, `serde_json`, `libc`.
- Frontend: React 19, zustand, xterm.js, Vite, and Vitest.

## Architectural Constraints

- **The slot is only mutated under lock and is always restored.** `AccountStore.write_slot` raises if the lock is not held; probes, session starts, and switches restore the slot in `finally` (except intentional retention after a successful handoff), and interrupted logins restore via `recover_slot`. Background refreshes yield whenever an interactive caller waits.
- **When in doubt, don't supervise or block.** Hooks always reply `{}`; ambiguous errors warn without forcing a switch; accounts with unknown model catalogs are never marked unsupported.
- **Desktop app never touches raw account data directly.** The shell only delegates through `agy-core` CLI commands (managing only session status files), and the frontend only accesses the backend through `bridge`.
- **Business rules live in `domain`.** `domain` depends on neither React, Zustand, nor the backend, making quota/catalog/session logic independently unit-testable and kept in parity with Python (`MODEL_CATALOG_SYSTEM.md`).
- **User-facing strings are written for humans.** `UserFacingError` separates human messages from technical log details, enforced by `test_user_copy.py`.
- **Automated tests never touch real `agy`.** `tests/__init__.py` points `probe.AGY_BIN` to a nonexistent path; real-binary checks live in manually run `e2e_*.py` scripts.
- **Code quality enforced by tooling.** `ruff` (including `RUF`, `UP`, `B`) & `mypy` (`strict`, `disallow_any_explicit`); ESLint (`strictTypeChecked`, no `any`) & strict `tsc`; Clippy `all`. Keep files concise (target ≤ 400 lines).
