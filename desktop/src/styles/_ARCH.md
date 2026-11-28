# styles — Global Stylesheets

> Overall Architecture: [ARCHITECTURE.md](../../../ARCHITECTURE.md) · Parent Module: [desktop/src — Frontend](../_ARCH.md)

## Overview

Ordered global CSS stylesheets imported in sequence by `main.tsx`: design tokens and base rules first, shared UI primitives second, and feature-specific layouts last.

## File Inventory

| File | Role | Responsibility | I/O/P |
| --- | --- | --- | --- |
| `accounts.css` | Helper | Discovered-account import list and the egress IP note. | — |
| `pages.css` | Helper | App shell, navigation rail, page header, menus, accounts table and switch control, tags, RT dialogs, dashboard and current-account cards, settings. | — |
| `base.css` | Helper | Global base typography, reset rules, and top-level flex layout. | — |
| `dialog.css` | Helper | Shared modal dialog container, backdrop, header/footer, and form field styles. | — |
| `dialogs.css` | Helper | Boot splash, notices, add-account flow and discovered-account styles. | — |
| `stage.css` | Helper | Top-of-window banners (update progress) and the start-up brand mark. | — |
| `tokens.css` | Helper | CSS custom properties defining dark base palette and system-aware light-mode overrides. | — |
| `tray.css` | Helper | Compact menu bar tray popover window layout, cards, badges, and action pills. | — |
| `ui.css` | Helper | Reusable UI primitive styles for buttons, spinners, switches, quota bars, and avatars. | — |

## Module Dependencies

- Depends on: None
- Used by: [`desktop/src`](../_ARCH.md) (`main.tsx`)
