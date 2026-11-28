# test — Frontend Test Support

> Overall Architecture: [ARCHITECTURE.md](../../../ARCHITECTURE.md) · Parent Module: [desktop/src — Frontend](../_ARCH.md)

## Overview

Vitest global setup, and mock backend harness installation & reset utilities.

## File Inventory

| File | Role | Responsibility | I/O/P |
| --- | --- | --- | --- |
| `harness.ts` | Helper | Installs `createMockBridge` into the app and cleanly resets Zustand stores between tests. | — |
| `setup.ts` | Helper | Global Vitest jsdom setup providing canvas, `matchMedia`, and `ResizeObserver` shims. | — |

## Module Dependencies

- Depends on: [`desktop/src/bridge`](../bridge/_ARCH.md), [`desktop/src/components/dialogs`](../components/dialogs/_ARCH.md), [`desktop/src/state`](../state/_ARCH.md)
- Used by: None
- External libraries: `@testing-library/react`, `@testing-library/user-event`, `vitest`
