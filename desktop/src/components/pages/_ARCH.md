# desktop/src/components/pages: Pages

> Overall Architecture: [ARCHITECTURE.md](../../../../ARCHITECTURE.md) · Parent Module: [components](../_ARCH.md)

## Overview

Full-window pages reached from the navigation rail: the dashboard and the accounts table.

## File Inventory

| File | Role | Responsibility | I/O/P |
| --- | --- | --- | --- |
| `AccountTableRow.tsx` | Core | One account row: selection, current-account highlight, tier/client badges, tags and note, Gemini and Claude 5-hour/weekly quota, status, 「切换」, refresh, RT, and more (tags/note, country page, verify, re-login, remove). | ✅ |
| `AccountsPage.test.tsx` | Test | Listing, search, filters, sorting, one-click switch and switch-only, expired logins, tags, RT export/view/import, single and batch removal. | — |
| `AccountsPage.tsx` | Core | Accounts table with search (email, tags, note), filters, sorting, batch RT export and removal, refresh, add / import (browser sign-in, machine discovery, pasted RT). | ✅ |
| `ClientsCard.tsx` | Core | Installed clients with running state and signed-in account: open as is, or pick an account to switch to and open. | ✅ |
| `CurrentAccountCard.tsx` | Core | Dashboard head: which account the switch target uses, its quota, and one click to the account with the most left. | ✅ |
| `DashboardPage.tsx` | Core | Current account card, counts, per-family average and recommended account with 「切换」, the clients card, and quota at a glance. | ✅ |
| `PageHeader.tsx` | Helper | Page title, subtitle and actions; draggable window region. | ✅ |
| `SettingsPage.tsx` | Core | Switch target and switch-then-open; background quota check interval, low-quota threshold and watched family, alert and auto-switch toggles. | ✅ |

## Module Dependencies

- Depends on: [`desktop/src/components`](../_ARCH.md), [`desktop/src/components/ui`](../ui/_ARCH.md), [`desktop/src/domain`](../../domain/_ARCH.md), [`desktop/src/state`](../../state/_ARCH.md)
- Used by: [`desktop/src`](../../_ARCH.md)
- External libraries: `react`
