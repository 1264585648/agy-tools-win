# agy-tools (Agy Manager)

A macOS multi-account manager, quota monitor, and desktop workspace for the official Antigravity CLI (`agy`).

> **100% Native Official `agy` CLI — Zero Extra Prompts, Zero Token Overhead, Zero Ban Risk**  
> Every session runs the official `agy` binary directly inside a real PTY terminal, **reusing your existing `agy` CLI and client configuration** (settings, MCP servers, skills, rules, and conversation history). **No injected system prompts, no extra wrapper toolkits, and zero extra token overhead** (unlike wrappers such as `t3code` or ACP clients that may inject additional prompts and tool schemas). **No reverse-engineered APIs, no protocol spoofing, and not even ACP** — running a session here is 100% identical to using Antigravity CLI directly in your own terminal. Account switching only swaps your already-authenticated login backup in the macOS Keychain slot between runs, while quota and tier metadata are observed passively via a read-only local loopback relay.

## Preview

![Agy Manager Workspace](assets/preview-main.png)

![Account Management with Ultra / Pro / Free Tiers & Quotas](assets/preview-accounts.png)

## Features

- **Subscription Tiers & Quota Overview**: Monitor 5-hour and weekly quota windows across Gemini and Claude/GPT model families, reset countdowns, **Ultra / Pro / Free** membership badges, exact region codes (`US`, `TW`, `JP`, etc.), and per-account model catalogs (highlighting `Leaving Soon` and `New` models).
- **Seamless Account Rotation (`agy-auto`)**: Automatically detects quota exhaustion via official `agy` Stop hooks, selects the next eligible account with the highest remaining quota that supports the session's model, and resumes the exact same `conversation_id`.
- **Desktop App ("Agy 管家")**: Built with Tauri v2, React 19, and xterm.js. Run multiple parallel terminal sessions, switch with `⌘1…⌘9`, click the header account chip to switch accounts mid-conversation, search terminal output, and toggle dark/light terminal themes.
- **Zero Third-Party Python Dependencies**: The `agylib` core uses only the Python standard library, interacting with the native macOS `security` Keychain CLI and `agy`.

## Requirements

- **OS**: macOS 12+
- **Python**: 3.10 or higher
- **Antigravity CLI**: `agy` installed (typically at `~/.local/bin/agy`)
- **Desktop Build (optional)**: Node.js + `pnpm`, Rust toolchain + `cargo-tauri`

## Quick Install

```bash
git clone https://github.com/Pursue-LLL/agy-tools.git
cd agy-tools

# 1. Install CLI tools only (symlinks into ~/.local/bin)
./install.sh

# 2. Build and install the macOS desktop app to /Applications/Agy 管家.app
./install.sh --desktop
```

## CLI Commands

| Command | Description |
| --- | --- |
| `agy-auto [agy args...]` | Launch `agy` under automatic quota-rotation supervision |
| `agyq` | Show quota and model overview across accounts (`-f` to force refresh) |
| `agy-who` | Show the account currently active in the Keychain slot |
| `agy-use <email>` | Switch the Keychain slot to another saved account |

## Architecture & Docs

For internal architecture, module layout, and data flows, see [ARCHITECTURE.md](ARCHITECTURE.md).

## Disclaimer

This project simply wraps and organizes the official `agy` CLI.

## License

[MIT](LICENSE)
