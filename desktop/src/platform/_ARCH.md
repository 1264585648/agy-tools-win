# platform — Platform Adapters

> Overall Architecture: [ARCHITECTURE.md](../../../ARCHITECTURE.md) · Parent Module: [desktop/src — Frontend](../_ARCH.md)

## Overview

Workarounds for host WebView/platform quirks, specifically out-of-order `mouseup`/`mousedown` tap events on macOS trackpads.

## File Inventory

| File | Role | Responsibility | I/O/P |
| --- | --- | --- | --- |
| `swappedClicks.test.ts` | Test | Verifies synthetic click synthesis on swapped mouseup/mousedown sequences without affecting normal clicks. | — |
| `swappedClicks.ts` | Helper | Trackpad tap fix translating ultra-fast macOS WebView taps where `mouseup` arrives before `mousedown` into proper click events. | ✅ |

## Module Dependencies

- Depends on: None
- Used by: [`desktop/src`](../_ARCH.md)
