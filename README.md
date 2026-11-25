# agy-tools (Agy Manager)

A macOS multi-account desktop manager and quota monitor for the official Antigravity CLI (`agy`).

> **100% Native Official `agy` CLI — Zero Extra Prompts, Zero Token Overhead, No API Spoofing**  
> Every session runs the official `agy` binary directly inside a real PTY terminal, **reusing your existing `agy` CLI and client configuration** (settings, MCP servers, skills, rules, and conversation history). **No injected system prompts, no extra wrapper toolkits, and zero extra token overhead** (unlike generic ACP clients or wrappers that may inject additional prompts and tool schemas). **No reverse-engineered APIs, no protocol spoofing, and not even ACP** — running a session here is 100% identical to using Antigravity CLI directly in your own terminal. Account switching only swaps your already-authenticated login backup in the macOS Keychain slot between runs, while quota and tier metadata are observed passively via a read-only local loopback relay.

## Preview

![Agy Manager Workspace](assets/preview-main.png)

![Active Terminal Session with Auto-Rotation & Account Switcher](assets/preview-session.png)

![Real CLI Session via agy-auto](assets/preview-cli.png)

![Account Management with Ultra / Pro / Free Tiers & Quotas](assets/preview-accounts.png)

![macOS Menu Bar Tray Popover](assets/preview-tray.png)

## One-Line Install (macOS)

Requires macOS 12+, Python 3.10+, and the official `agy` CLI installed (`~/.local/bin/agy`).

```bash
curl -fsSL https://raw.githubusercontent.com/lyleway/agy-tools/main/install.sh | bash
```

This downloads the prebuilt desktop app for your Mac (**Apple Silicon `arm64` & Intel `x86_64`**) from [GitHub Releases](https://github.com/lyleway/agy-tools/releases/latest) and installs **Agy 管家.app** to `/Applications` (no Rust or Node.js required).

> **Build from source**:
> ```bash
> curl -fsSL https://raw.githubusercontent.com/lyleway/agy-tools/main/install.sh | bash -s -- --build
> ```

## Features

- **Subscription Tiers & Quota Overview**: Monitor 5-hour and weekly quota windows across Gemini and Claude/GPT model families, reset countdowns, **Ultra / Pro / Free** membership badges, current egress IP region codes (`US`, `TW`, `JP`, etc.), and per-account model catalogs (highlighting `Leaving Soon` and `New` models).
- **Per-Account Refresh & One-Click Recovery**: Refresh any single account on demand with scoped loading feedback, surface Google's `verify_url` directly with a **Verify** (`去验证`) action when an account triggers an eligibility check, and jump straight to **Re-login** (`重新登录`) on auth failures.
- **Seamless Account Rotation**: Automatically detects quota exhaustion via official `agy` Stop hooks, selects the next eligible account with the highest remaining quota that supports the session's model, and resumes the exact same `conversation_id`.
- **Instant Account Switch**: Click the active account chip in the session header to switch accounts mid-conversation (automatically falls back to the target account's default model if the original model is unsupported).
- **macOS Menu Bar Tray**: Click the status bar icon anytime to view the active slot, per-account tiers/quotas, rotation status (`自动轮换`), collapsible cards, single-account or full quota refresh, or bring back the main window.
- **Clean Native Workspace**: Built with Tauri v2, React 19, and xterm.js. Multi-session tabs with `⌘1…⌘9` shortcuts, terminal search, dark/light theme toggle, and a collapsible single-line account summary bar.

## Why Native PTY + Supervisor (vs. ACP Clients)

| Dimension | `agy-tools` (Native PTY + Supervisor) | ACP-Based Clients |
| --- | --- | --- |
| **Fidelity & Features** | Runs the official `agy` binary directly in a real PTY — 100% native tool approvals, MCP output, slash commands, shortcuts, and TUI rendering with zero protocol loss. | Must translate agent events into generic JSON-RPC messages and redraw UI; newly added CLI behaviors often lag or lose detail. |
| **Multi-Account Rotation** | Built-in parent supervisor + Keychain slot swapping + Stop hook detection: automatically switches to a healthy account with remaining quota mid-conversation and resumes the exact `--conversation=<id>`. | Supports configuring multiple `antigravity-acp` `providerInstances` and switching between them manually, without automatic mid-conversation quota-exhaustion handoff. |
| **Cross-Account Awareness** | Aggregates per-account tiers (`Ultra`/`Pro`/`Free`), region eligibility, egress IP, and model catalogs (e.g. Gemini 4 access) across all saved accounts before you start or rotate. | Probes quota per configured `providerInstance`, without unified cross-account tier, region, or Gemini 4 catalog comparison. |
| **Zero Overhead & Upgrade-Safe** | Zero extra system prompts or wrapper token overhead; immune to upstream `agy` UI/model/tool updates as long as CLI flags and Stop hooks remain intact. | May inject adapter prompts/tool schemas and requires protocol schema updates as upstream CLIs evolve. |

## Architecture & Docs

For internal architecture, module layout, and data flows, see [ARCHITECTURE.md](ARCHITECTURE.md).

## Disclaimer

This project simply wraps and unifies the management of the official `agy` CLI—including fetching quota information directly through the official CLI—in full compliance with official usage guidelines.

## License

[MIT](LICENSE)
