# src — Rust Shell Source

> Overall Architecture: [ARCHITECTURE.md](../../../ARCHITECTURE.md) · Parent Module: [desktop/src-tauri — Rust Shell](../_ARCH.md)

## Overview

`commands` exposes all Tauri RPC entrypoints for the frontend, routing short JSON queries to `core`, and long-running JSONL commands to `stream`.
`proc`, `pty`, `shell_env`, and `status` provide shared low-level infrastructure.

## File Inventory

| File | Role | Responsibility | I/O/P |
| --- | --- | --- | --- |
| `commands.rs` | Core | Tauri command handlers delegating short queries (`health`, `accounts`, `remove_accounts`, `set_account_meta`, client launch with optional switch-only, account discovery/import, RT view/export/import), streaming jobs, and in-app updates off the main thread with human-readable error strings. | ✅ |
| `core.rs` | Core | Python core executor resolving `agy-core` (app bundle resources or dev tree) and running short JSON subcommands under the user's login shell environment, optionally feeding stdin (pasted tokens never go on the command line). | ✅ |
| `lib.rs` | Core | App builder registering plugins, commands, native menu & tray icon, and teardown cleanup of streaming jobs and the updater. | ✅ |
| `main.rs` | Helper | Binary entrypoint invoking `lib::run` with Windows console suppression in release builds. | ✅ |
| `menu.rs` | Helper | Native macOS menu bar builder (App About metadata, Edit, View, Window menus) forwarding selections via `lib.rs` menu events. | ✅ |
| `proc.rs` | Helper | Bounded-timeout process runner (optional stdin input) collecting stdout/stderr cleanly without hanging on orphaned background pipe holders. | ✅ |
| `release.rs` | Core | Pure GitHub Releases metadata parser, semver comparator, and macOS architecture asset + SHA-256 extractor. | — |
| `shell_env.rs` | Core | Login shell environment resolver capturing user `PATH` and UTF-8 locale once for consistent CLI execution. | ✅ |
| `stream.rs` | Core | Streaming task manager running `agy-core refresh` and `agy-core add-account`, emitting JSONL lines and final `exit` events, and piping auth codes to stdin. | ✅ |
| `updater.rs` | Core | Self-contained macOS in-app updater checking GitHub Releases via `curl`, verifying SHA-256 digests and bundle integrity in staging, and atomically swapping + relaunching the `.app` with backup rollback on restart. | ✅ |

## Module Dependencies

- Depends on: None
- Used by: None
- External libraries: `libc`, `serde`, `serde_json`, `tauri`
