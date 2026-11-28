# components — UI Components

> Overall Architecture: [ARCHITECTURE.md](../../../ARCHITECTURE.md) · Parent Module: [desktop/src — Frontend](../_ARCH.md)

## Overview

Navigation rail, pages, launch menu and banners, with modal dialogs in `dialogs/` and reusable controls in `ui/`.
Components read `state` and `domain`, calling `bridge` directly only for one-shot actions (adding accounts, directory picking, quitting, installing hooks, retrying startup).

## File Inventory

| File | Role | Responsibility | I/O/P |
| --- | --- | --- | --- |
| `BootScreen.tsx` | Helper | Startup splash screen showing progress or actionable blocking errors with retry. | ✅ |
| `DialogHost.tsx` | Core | Modal stack renderer isolating interaction to the topmost dialog. | ✅ |
| `LaunchMenu.tsx` | Core | Per-account menu opening any installed client (Antigravity desktop client, Antigravity IDE, IDE plugin) signed in as that account; running clients hot-switch. | ✅ |
| `NavRail.tsx` | Core | Main navigation rail (Dashboard, Accounts) and version/about entry. | ✅ |
| `TrayPopover.test.tsx` | Test | Menu bar tray popover tests covering slot display, collapsible cards, per-card refresh, verify links, and cooldown-gated auto-refresh. | — |
| `TrayPopover.tsx` | Core | macOS menu bar tray popover displaying active Keychain slot, tiers, rotation badges, collapsible quota cards, single-account refresh, update jump action, and open-window actions. | ✅ |
| `UpdateBanner.test.tsx` | Test | In-app updater banner tests covering one-click download and restart, and failure retry fallback. | — |
| `UpdateBanner.tsx` | Core | Top workspace banner displaying new GitHub Releases and driving one-click download, verification, and safe restart updates. | ✅ |
| `dialogs/` | Submodule | `dialogs` — Modal dialogs for Add Account, account discovery, RT view/import, and About. | [_ARCH.md](dialogs/_ARCH.md) |
| `pages/` | Submodule | `pages`: Dashboard and Accounts pages, account table rows, and the shared page header. | [_ARCH.md](pages/_ARCH.md) |
| `ui/` | Submodule | `ui` — Pure presentational primitives (`Button`, `Dialog`, `Icon`, `Switch`, `QuotaBar`, `Avatar`, `TierBadge`, `Gemini4Badge`, `Toasts`). | [_ARCH.md](ui/_ARCH.md) |

## Module Dependencies

- Depends on: [`desktop/src/bridge`](../bridge/_ARCH.md), [`desktop/src/components/dialogs`](dialogs/_ARCH.md), [`desktop/src/components/ui`](ui/_ARCH.md), [`desktop/src/domain`](../domain/_ARCH.md), [`desktop/src/state`](../state/_ARCH.md)
- Used by: [`desktop/src`](../_ARCH.md)
- External libraries: `react`
