# dialogs — Modal Dialogs

> Overall Architecture: [ARCHITECTURE.md](../../../../ARCHITECTURE.md) · Parent Module: [components — UI Components](../_ARCH.md)

## Overview

Modal dialogs for signing in new accounts, importing discovered accounts, viewing / importing refresh tokens, and app info.

## File Inventory

| File | Role | Responsibility | I/O/P |
| --- | --- | --- | --- |
| `AboutDialog.test.tsx` | Test | About dialog opening from the navigation rail, version/author metadata, external GitHub/X links, and closing. | — |
| `AboutDialog.tsx` | Helper | About modal showing app version, author credits, open-source license, and clickable browser links. | ✅ |
| `AccountMetaDialog.test.ts` | Test | Tag text parsing (comma separated, spaces kept inside a tag). | — |
| `AccountMetaDialog.tsx` | Core | Edit an account's tags (typed or picked from tags in use) and note. | ✅ |
| `AddAccountDialog.test.tsx` | Test | Add Account OAuth onboarding tests covering login links, browser-launch fallback, cancellation, and modal stack behavior. | — |
| `AddAccountDialog.tsx` | Core | Add Account modal guiding browser Google OAuth, displaying login URLs, submitting authorization codes, and reporting results. | ✅ |
| `ImportTokensDialog.tsx` | Core | Paste refresh tokens (lines or exported JSON) to add accounts, listing each token's outcome. | ✅ |
| `RemoveAccountsDialog.tsx` | Core | Confirm removing several selected accounts at once. | ✅ |
| `TokenDialog.tsx` | Core | One account's refresh token, read on open, masked until revealed, with copy and export. | ✅ |
| `useAddAccountFlow.ts` | Core | Hook managing a single OAuth onboarding attempt: launching, tracking streaming events, and cancelling cleanly when closed. | ✅ |

## Module Dependencies

- Depends on: [`desktop/src/bridge`](../../bridge/_ARCH.md), [`desktop/src/components/ui`](../ui/_ARCH.md), [`desktop/src/domain`](../../domain/_ARCH.md), [`desktop/src/state`](../../state/_ARCH.md)
- Used by: [`desktop/src/components`](../_ARCH.md), [`desktop/src/test`](../../test/_ARCH.md)
- External libraries: `react`
