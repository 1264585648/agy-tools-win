# src — Rust Shell Source

> Overall Architecture: [ARCHITECTURE.md](../../../ARCHITECTURE.md) · Parent Module: [desktop/src-tauri — Rust Shell](../_ARCH.md)

## Overview

`commands` exposes all Tauri RPC entrypoints for the frontend, routing short JSON queries to `core`, long-running JSONL commands to `stream`, and interactive PTY terminals to `sessions`.
`proc`, `pty`, `shell_env`, and `status` provide shared low-level infrastructure.

## File Inventory

| File | Role | Responsibility | I/O/P |
| --- | --- | --- | --- |
| `commands.rs` | Core | Tauri command handlers delegating short queries (`health`, `accounts`, `conversations`, `set_rotation`, `remove_account`), streaming jobs, PTY sessions, and in-app updates off the main thread with human-readable error strings. | ✅ |
| `core.rs` | Core | Python core executor resolving `agy-core` (app bundle resources or dev tree) and running short JSON subcommands under the user's login shell environment. | ✅ |
| `lib.rs` | Core | App builder registering plugins, commands, native menu & tray icon, quit confirmation while sessions are live, teardown cleanup, and stale status file pruning. | ✅ |
| `main.rs` | Helper | Binary entrypoint invoking `lib::run` with Windows console suppression in release builds. | ✅ |
| `menu.rs` | Helper | Native macOS menu bar builder (App About metadata, Session, Edit, View, Window menus) forwarding selections via `lib.rs` menu events. | ✅ |
| `proc.rs` | Helper | Bounded-timeout process runner collecting stdout/stderr cleanly without hanging on orphaned background pipe holders. | ✅ |
| `pty.rs` | Core | Cross-platform PTY spawner opening pseudo-terminal pairs with explicit environment, cwd, initial dimensions, read/write streams, and resize handles. | ✅ |
| `release.rs` | Core | Pure GitHub Releases metadata parser, semver comparator, and macOS architecture asset + SHA-256 extractor. | — |
| `sessions.rs` | Core | Active session manager pairing one PTY running `agy-core launch` per session, forwarding raw terminal bytes via Tauri channels, watching status files, and gracefully stopping `agy` or process trees. | ✅ |
| `shell_env.rs` | Core | Login shell environment resolver capturing user `PATH` and UTF-8 locale once for consistent CLI execution. | ✅ |
| `status.rs` | Core | Watches per-session `SessionStatus` JSON files emitted by the core, emits changes to the UI, and prunes expired state files. | ✅ |
| `stream.rs` | Core | Streaming task manager running `agy-core refresh` and `agy-core add-account`, emitting JSONL lines and final `exit` events, and piping auth codes to stdin. | ✅ |
| `updater.rs` | Core | Self-contained macOS in-app updater checking GitHub Releases via `curl`, verifying SHA-256 digests and bundle integrity in staging, and atomically swapping + relaunching the `.app` with backup rollback on restart. | ✅ |

## Module Dependencies

- Depends on: None
- Used by: None
- External libraries: `libc`, `portable_pty`, `serde`, `serde_json`, `tauri`
