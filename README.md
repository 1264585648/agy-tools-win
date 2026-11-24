# agy-tools（Agy 管家）

面向 macOS 的 Antigravity CLI（`agy`）多账号管理工具与桌面端，支持多账号额度监控、自动/固定换号续接、会员等级识别与模型兼容性校验。

## 界面预览

![Agy 管家主界面](assets/preview-main.png)

![账号管理与多账号额度详情](assets/preview-accounts.png)

## 核心特性

- **多账号额度与订阅概览**：统一查看各账号 5 小时 / 每周额度、重置倒计时、`Ultra` / `Pro` / `Free` 会员类型、地区码与可用模型清单（标注 `即将下线` / `新`）。
- **无感自动轮换**：通过 `agy-auto` 监管会话，额度耗尽时自动切换到剩余额度最充足且支持当前模型的账号，并以同一个 `conversation_id` 续接对话。
- **桌面端「Agy 管家」**：基于 Tauri v2 + React + xterm.js，支持多会话并行、`⌘1…⌘9` 快捷键切换、顶栏一键换号续接、终端搜索与暗/亮主题自适应。
- **零第三方 Python 依赖**：核心 `agylib` 仅使用 Python 标准库，直接复用 macOS `security` 钥匙串与官方 `agy` CLI。

## 环境要求

- **操作系统**：macOS 12+
- **Python**：3.10 及以上
- **Antigravity CLI**：已安装 `agy`（默认位于 `~/.local/bin/agy`）
- **构建桌面端额外依赖**：Node.js + `pnpm`、Rust 工具链 + `cargo-tauri`

## 快速安装

```bash
git clone https://github.com/Pursue-LLL/agy-tools.git
cd agy-tools

# 1. 仅安装命令行工具（软链到 ~/.local/bin）
./install.sh

# 2. 同时编译并安装 macOS 桌面应用到 /Applications/Agy 管家.app
./install.sh --desktop
```

## 常用命令行

| 命令 | 说明 |
| --- | --- |
| `agy-auto [agy 参数...]` | 在自动轮换监管下启动 `agy` 会话 |
| `agyq` | 查看各账号额度与模型概览（`-f` 强制刷新） |
| `agy-who` | 查看当前钥匙串槽位中的账号 |
| `agy-use <email>` | 切换当前槽位账号 |

## 架构与文档

完整架构设计与模块说明见 [ARCHITECTURE.md](ARCHITECTURE.md)。

## 免责声明

本项目为独立开源的本地辅助工具，仅通过调用用户本机已安装的官方 `agy` CLI 与系统钥匙串进行多账号状态管理与会话调度，与 Google 或 Antigravity 官方无任何隶属或授权关系。请遵守相关服务的使用条款，并妥善保管本机钥匙串凭据。

## License

[MIT](LICENSE)
