# Agy 管家 for Windows

Windows port of [lyleway/agy-tools](https://github.com/lyleway/agy-tools): a multi-account manager and quota monitor for Antigravity (the `agy` CLI, the Antigravity client and the IDE).

**[Homepage](https://1264585648.github.io/agy-tools-win/) · [Download](https://1264585648.github.io/agy-tools-win/download.html) · [Releases](https://github.com/1264585648/agy-tools-win/releases/latest)**

![Dashboard](docs/assets/dashboard.jpg)

- Direct Cloud Code quota queries for every saved account (about 5 s for 7 accounts, without starting `agy` or switching logins).
- Open the Antigravity client, the IDE or ACP as any account from one click; expired logins are greyed out.
- Discover and import accounts already signed in on this machine (agy, Antigravity Tools), plus bulk RT export and import.
- Logins stay in Windows Credential Manager.

Requires Windows 10/11 x64, Python 3.10+ on `PATH` and the official `agy` CLI. Grab the installer from [Releases](https://github.com/1264585648/agy-tools-win/releases/latest); the Windows section below covers the CLI tools and building from source.

**Releasing:** bump `version` in `desktop/src-tauri/tauri.conf.json` (plus `desktop/package.json` and `desktop/src-tauri/Cargo.toml`), commit, then push a matching tag (`git tag v1.2.0 && git push github v1.2.0`). The Release workflow runs the tests, builds the NSIS installer and publishes it with a SHA-256 file. Running the workflow by hand only builds the installer as an artifact.

---

*The upstream macOS README follows.*

# agy-tools (Agy Manager)

A macOS multi-account desktop manager and quota monitor for the official Antigravity CLI (`agy`).

> **100% Native Official `agy` CLI — Zero Extra Prompts, Zero Token Overhead, No API Spoofing**  
> Every session runs the official `agy` binary directly inside a real PTY terminal, **reusing your existing `agy` CLI and client configuration** (settings, MCP servers, skills, rules, and conversation history). **No injected system prompts, no extra wrapper toolkits, and zero extra token overhead** (unlike generic ACP clients or wrappers that may inject additional prompts and tool schemas). **No reverse-engineered APIs, no protocol spoofing, and not even ACP** — running a session here is 100% identical to using Antigravity CLI directly in your own terminal. Account switching only swaps your already-authenticated login backup in the macOS Keychain slot between runs, while quota and tier metadata are observed passively via a read-only local loopback relay.

## Preview

![Agy Manager Workspace & Live Official agy Session](assets/preview-session.png)

![New Session — Choose Auto-Rotation or Specific Account & Model](assets/preview-new-session.png)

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

## Windows

Requirements: Windows 10+, Python 3.10+, the official `agy` CLI (`%LOCALAPPDATA%\agy\bin\agy.exe`).

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1          # CLI tools + agy hooks
powershell -ExecutionPolicy Bypass -File install.ps1 -NoHook  # CLI tools only
```

The installer copies the Python core to `%LOCALAPPDATA%\agy-tools\app`, writes `.cmd` launchers
(`agy-auto`, `agyq`, `agy-use`, `agy-who`, `agy-core`) to `%LOCALAPPDATA%\agy-tools\bin` and adds
that folder to the user `PATH`. Re-run it after pulling changes.

How the Windows port differs (all OS differences live in `agylib/osapi/`):

- Logins live in Windows Credential Manager (`gemini:antigravity`, backups `gemini-agy-backup:<email>`).
- The slot lock uses `LockFileEx`; processes are listed with Toolhelp/`NtQueryInformationProcess` instead of `ps`.
- Probes stop `agy` from opening a browser with a tiny `rundll32.exe` stand-in compiled once by the
  .NET Framework C# compiler; it records the sign-in URL instead.
- Hooks run `.cmd` launchers; supervised and pass-through sessions are answered without starting Python.
- Proxy: `settings.json` (`auto` probes `127.0.0.1:7890`, `custom`, `off`) is applied to `agy` and the relay.
- Desktop app: `cd desktop && pnpm install && pnpm dlx @tauri-apps/cli@2 build --bundles nsis`
  (pnpm 11 hangs while linking when the repo path has non-ASCII characters; build through an
  ASCII junction, e.g. `New-Item -ItemType Junction D:\dev-cache\agy-tools-win -Target <repo>`). App shortcuts use
  Ctrl+Shift (plain Ctrl keys stay with the terminal); in-app updates are macOS-only.
- Stopping a session on Windows ends the process tree at once (no SIGTERM), so a slot borrowed in
  the first seconds of a launch is not handed back; `agy-use` fixes it.

Tests: `python -m unittest discover -s tests -t .` (about 3 s) and `cargo test` in `desktop/src-tauri`.

## Features

- **Subscription Tiers & Quota Overview**: Monitor 5-hour and weekly quota windows across Gemini and Claude/GPT model families, reset countdowns, **Ultra / Pro / Free** membership badges, current egress IP region codes (`US`, `TW`, `JP`, etc.), and per-account model catalogs (highlighting `Leaving Soon` and `New` models).
- **Per-Account Refresh & One-Click Recovery**: Refresh any single account on demand with scoped loading feedback, surface Google's `verify_url` directly with a **Verify** action when an account triggers an eligibility check, and jump straight to **Re-login** on auth failures.
- **Seamless Account Rotation & Per-Session Account Selection**: Pick **Auto-rotation** or pin any **specific account** directly in the New Session dialog (with live Gemini/Claude quotas, tiers, and Gemini 4 Neon/Carbon support badges). For rotating sessions, automatically detects quota exhaustion via official `agy` Stop hooks, selects the next eligible account with the highest remaining quota that supports the session's model, and resumes the exact same `conversation_id`.
- **Instant Account Switch**: Click the active account chip in the session header to switch accounts mid-conversation (automatically falls back to the target account's default model if the original model is unsupported).
- **macOS Menu Bar Tray**: Click the status bar icon anytime to view the active slot, per-account tiers/quotas, auto-rotation status, collapsible cards, single-account or full quota refresh, or bring back the main window.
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
