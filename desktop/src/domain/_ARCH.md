# domain — Domain Rules

> Overall Architecture: [ARCHITECTURE.md](../../../ARCHITECTURE.md) · Parent Module: [desktop/src — Frontend](../_ARCH.md)

## Overview

Pure functions and types for quota & health semantics, per-account model catalogs, account filters and dashboard overview, Gemini 4 Neon/Carbon capability detection, and display formatting.
Zero dependency on React or the backend, enabling isolated unit testing.

## File Inventory

| File | Role | Responsibility | I/O/P |
| --- | --- | --- | --- |
| `catalog.test.ts` | Test | Per-account model catalog compatibility rule tests. | — |
| `catalog.ts` | Core | Checks whether an account can run a given model ID; avoids false negatives when catalog is unknown. | ✅ |
| `format.test.ts` | Test | Tests for reset countdowns, compact durations, freshness ages, and path formatting. | — |
| `format.ts` | Helper | Presentation helpers formatting timestamps, countdown durations, filesystem paths, and account display labels. | ✅ |
| `gemini4.test.ts` | Test | Tests for Gemini 4 Neon/Carbon capability checks and aggregate account counts. | — |
| `gemini4.ts` | Core | Determines whether an account's model catalog supports both Gemini 4 Neon and Gemini 4 Carbon (`null` when unknown). | ✅ |
| `lowQuota.ts` | Core | Whether an account is below the low-quota threshold on the watched family, and the best account to take over. | ✅ |
| `overview.test.ts` | Test | Account filters and dashboard statistics / recommendations. | — |
| `overview.ts` | Core | Account search (email, tags, note), filters and sorting, and dashboard counts, family averages and recommended accounts. | ✅ |
| `palette.test.ts` | Test | Account color assignment and persistence parsing tests. | — |
| `palette.ts` | Helper | Deterministic per-account color palette assignments consistent across avatars and quota bars. | ✅ |
| `quota.test.ts` | Test | Quota calculation, health classification, auto-pick scoring, and refresh gating tests. | — |
| `quota.ts` | Core | Remaining quota, health/stale semantics, and refresh cooldown/due checks matching the core's rules. | ✅ |
| `region.test.ts` | Test | Region restriction mapping, country check URLs, and egress IP mark tests. | — |
| `region.ts` | Core | Google account region restriction detection, official country check URL builder, and recent egress IP display helpers. | ✅ |
| `tier.test.ts` | Test | Subscription tier parsing tests (`Ultra` / `Pro` / `Free`). | — |
| `tier.ts` | Core | Normalizes Cloud Code tier metadata into display badges and labels. | ✅ |
| `types.ts` | Core | Canonical domain interfaces (`Account`, `Quota`, `Model`, clients, `Health`, refresh-token export/import results) matching `agy-core` JSON payloads. | ✅ |

## Module Dependencies

- Depends on: None
- Used by: [`desktop/src/bridge`](../bridge/_ARCH.md), [`desktop/src/components`](../components/_ARCH.md), [`desktop/src/components/dialogs`](../components/dialogs/_ARCH.md), [`desktop/src/components/ui`](../components/ui/_ARCH.md), [`desktop/src/state`](../state/_ARCH.md)
