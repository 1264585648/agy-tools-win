# desktop/src — Frontend

> Overall Architecture: [ARCHITECTURE.md](../../ARCHITECTURE.md) · Parent Module: [desktop — Desktop Application](../_ARCH.md)

## Overview

React + Zustand frontend structured into domain rules (`domain`), stores (`state`), UI (`components`), backend bridge (`bridge`), and pages (`components/pages`).
UI layers communicate with the backend exclusively through `bridge` (Tauri bridge in desktop windows, simulated mock bridge in plain browsers).

## File Inventory

| File | Role | Responsibility | I/O/P |
| --- | --- | --- | --- |
| `App.test.tsx` | Test | Application start-up, dashboard/accounts navigation, opening clients with a chosen account, menu actions, and click handling. | — |
| `App.tsx` | Core | Root application component routing startup state vs. main workspace (navigation rail with Dashboard and Accounts pages, dialogs, toasts), wiring backend events, quota timers, `⌘1…⌘9` tab shortcuts, and macOS trackpad click fixes. | ✅ |
| `main.tsx` | Helper | Frontend entrypoint loading ordered stylesheets and mounting `<App />` or `<TrayPopover />` into `#root`. | ✅ |
| `bridge/` | Submodule | `bridge` — Backend bridge: sole boundary to backend via `types`, Tauri implementation (`tauri`), and browser mock (`mock`, `mock-data`). | [_ARCH.md](bridge/_ARCH.md) |
| `components/` | Submodule | `components` — UI: navigation rail, pages, launch menu and banners, with modals under `dialogs` and shared primitives under `ui`. | [_ARCH.md](components/_ARCH.md) |
| `domain/` | Submodule | `domain` — Pure domain rules: quota & health calculation, model catalogs, account filters and dashboard overview, Gemini 4 Neon/Carbon detection, and formatting. | [_ARCH.md](domain/_ARCH.md) |
| `platform/` | Submodule | `platform` — Platform fixes compensating for macOS trackpad out-of-order mouseup/mousedown events. | [_ARCH.md](platform/_ARCH.md) |
| `state/` | Submodule | `state` — Zustand state stores (`ui`, `accounts`, `ide`), RT actions, user commands, backend event wiring, and local preferences. | [_ARCH.md](state/_ARCH.md) |
| `styles/` | Submodule | `styles` — Ordered global CSS layers: design tokens and base layout, shared controls, and feature panels. | [_ARCH.md](styles/_ARCH.md) |
| `test/` | Submodule | `test` — Frontend Vitest helpers: global setup, and mock bridge harness. | [_ARCH.md](test/_ARCH.md) |

## Module Dependencies

- Depends on: [`desktop/src/bridge`](bridge/_ARCH.md), [`desktop/src/components`](components/_ARCH.md), [`desktop/src/components/ui`](components/ui/_ARCH.md), [`desktop/src/platform`](platform/_ARCH.md), [`desktop/src/state`](state/_ARCH.md)
- Used by: None
- External libraries: `react`, `react-dom`
