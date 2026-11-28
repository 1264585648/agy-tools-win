# desktop/src/components/pages: Pages

> Overall Architecture: [ARCHITECTURE.md](../../../../ARCHITECTURE.md) · Parent Module: [components](../_ARCH.md)

## Overview

Full-window pages reached from the navigation rail: the dashboard and the accounts table.

## File Inventory

| File | Role | Responsibility | I/O/P |
| --- | --- | --- | --- |
| `AccountTableRow.tsx` | Core | One account row: selection, tier/rotation/where-signed-in badges, Gemini and Claude 5-hour/weekly quota, status, launch menu, refresh, RT, and more actions (rotation, country page, verify, re-login, remove). | ✅ |
| `AccountsPage.test.tsx` | Test | Listing, search and filters, RT export of selected/all, masked RT view and copy, client launch menu (incl. expired logins and no installed client), removal, RT import. | — |
| `AccountsPage.tsx` | Core | Accounts table with search, filters, bulk RT export, refresh, add / import (browser sign-in, machine discovery, pasted RT). | ✅ |
| `ClientsCard.tsx` | Core | Installed clients with running state and signed-in account: open as is, or pick an account to switch to and open. | ✅ |
| `DashboardPage.tsx` | Core | Counts, per-family average and recommended account with one-click open, the clients card, and quota at a glance. | ✅ |
| `PageHeader.tsx` | Helper | Page title, subtitle and actions; draggable window region. | ✅ |

## Module Dependencies

- Depends on: [`desktop/src/components`](../_ARCH.md), [`desktop/src/components/ui`](../ui/_ARCH.md), [`desktop/src/domain`](../../domain/_ARCH.md), [`desktop/src/state`](../../state/_ARCH.md)
- Used by: [`desktop/src`](../../_ARCH.md)
- External libraries: `react`
