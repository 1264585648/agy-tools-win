# state — State & Commands

> Overall Architecture: [ARCHITECTURE.md](../../../ARCHITECTURE.md) · Parent Module: [desktop/src — Frontend](../_ARCH.md)

## Overview

Zustand state stores (`ui`, `accounts`, `ide`), RT actions, user command dispatchers, backend event wiring, and persistent local preferences.
Stores call `bridge` for backend actions and delegate business rules to `domain`.

## File Inventory

| File | Role | Responsibility | I/O/P |
| --- | --- | --- | --- |
| `accounts.test.ts` | Test | Account store tests covering loading, rotation toggling, removal, country page launch, and active/yield-gated quota refreshes. | — |
| `accounts.ts` | Core | Accounts Zustand store managing snapshot, account colors, window-focus gating, and full or single-account refresh orchestration. | ✅ |
| `ide.ts` | Core | Client status from the snapshot, the switch target and its current account, and opening / one-click switching (hot switch when running, optional switch-only). | ✅ |
| `commands.test.ts` | Test | User command tests for launch, close, quit, resume, and menu actions. | — |
| `commands.ts` | Core | Action handlers triggered by menus and buttons (page switching, About, in-app updates, quit). | ✅ |
| `prefs.ts` | Helper | Safe `localStorage` persistence for account colors; corrupt values fall back cleanly. | ✅ |
| `settings.ts` | Core | User settings in localStorage shared with the tray window: switch target, open after switch, check interval, threshold, watched family, alert, auto-switch. | ✅ |
| `tokens.ts` | Core | Refresh-token actions: masking, clipboard copy, export via save dialog, and import with toasts. | ✅ |
| `ui.ts` | Core | UI Zustand store tracking the current page, modal stack, toast queue, startup readiness, and workspace stage dimensions. | ✅ |
| `useNow.ts` | Helper | Periodic clock hook keeping relative timestamps and reset countdowns live. | ✅ |
| `watcher.test.ts` | Test | Alerting once, watched family, auto-switch target and launch mode, retry pause, cool-down, stale candidates, refresh in progress, another window's switch, schedule changes. | — |
| `watcher.ts` | Core | Low-quota watch: scheduled quiet refresh of the current account (also in the background), alert once per drop, optional auto-switch to the best recently-checked account with retry pause and cool-down. | ✅ |
| `wiring.test.ts` | Test | Integration tests for startup health checks, hook auto-fix, event listeners, refresh timers, and periodic/focus update checks. | — |
| `wiring.ts` | Core | Connects frontend stores to backend event streams, initial checks, foreground refresh/update timers, and hook repairs. | ✅ |

## Module Dependencies

- Depends on: [`desktop/src/bridge`](../bridge/_ARCH.md), [`desktop/src/domain`](../domain/_ARCH.md)
- Used by: [`desktop/src`](../_ARCH.md), [`desktop/src/components`](../components/_ARCH.md), [`desktop/src/components/dialogs`](../components/dialogs/_ARCH.md), [`desktop/src/components/ui`](../components/ui/_ARCH.md), [`desktop/src/test`](../test/_ARCH.md)
- External libraries: `react`, `zustand`
