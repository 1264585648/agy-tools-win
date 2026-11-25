# agy 管家 — 整体架构

## 架构概览

agy 管家让一个人用多个 Google 账号使用 Antigravity CLI（`agy`）：账号额度用完时自动换号并接着干，并能为每个会话固定账号或模型。它由三层组成：

- **桌面应用**（`desktop`）：React 前端经 Tauri 命令与事件使用 Rust 外壳；外壳在伪终端里运行 Python 核心，窗口里的终端就是 `agy` 本身。
- **Python 核心**（`agylib`，入口在 `bin`）：账号与额度、每账号模型清单、会话监管与换号、钩子。只用标准库。
- **agy 与 macOS 钥匙串**：agy 启动时从钥匙串的一个槽位读取登录；换号就是把另一个账号的登录备份写进这个槽位。

同一套核心也直接服务终端里的 `agy-auto`（监管 agy）、`agyq`（额度概览）、`agy-who` 与 `agy-use`（查看与切换账号）。

```mermaid
flowchart TB
    subgraph desktop["desktop 桌面应用"]
        front["src 前端<br/>React + zustand + xterm"]
        shell["src-tauri 外壳<br/>窗口 / 菜单 / 终端会话"]
        front <-->|"Tauri 命令与事件"| shell
    end
    shell -->|"agy-core 命令<br/>JSON / 逐行事件 / 伪终端"| core["agylib Python 核心"]
    term["终端里的 agy-auto / agyq / agy-who / agy-use"] --> core
    core --> slot["macOS 钥匙串槽位与账号备份"]
    core --> agy["agy 进程"]
    agy -->|"Stop / PreInvocation 钩子"| hook["bin 钩子脚本"]
    hook --> core
    core --> state["~/.cache/agy-tools<br/>额度缓存 / 模型清单 / 会话状态 / 日志"]
```

## 模块导航

| 模块 | 职责 | 文档 |
| --- | --- | --- |
| `agylib` | Python 核心 | [_ARCH.md](agylib/_ARCH.md)；方案：[MODEL_CATALOG_SYSTEM.md](agylib/MODEL_CATALOG_SYSTEM.md)、[ACCOUNT_ROTATION_SYSTEM.md](agylib/ACCOUNT_ROTATION_SYSTEM.md) |
| `bin` | 命令行入口与两个 agy 钩子脚本 | [_ARCH.md](bin/_ARCH.md) |
| `tests` | Python 测试、夹具与 golden 文件 | [_ARCH.md](tests/_ARCH.md) |
| `desktop` | 桌面应用的构建配置 | [_ARCH.md](desktop/_ARCH.md) |
| `desktop/src` | 前端 | [_ARCH.md](desktop/src/_ARCH.md) |
| `desktop/src/domain` | 领域规则（额度、模型清单、会话、格式化） | [_ARCH.md](desktop/src/domain/_ARCH.md) |
| `desktop/src/state` | 状态仓库、用户命令、后端接线 | [_ARCH.md](desktop/src/state/_ARCH.md) |
| `desktop/src/bridge` | 前端对后端的接口、Tauri 实现与模拟实现 | [_ARCH.md](desktop/src/bridge/_ARCH.md) |
| `desktop/src/components` | 界面（`dialogs` 对话框、`ui` 通用控件） | [_ARCH.md](desktop/src/components/_ARCH.md) |
| `desktop/src/terminal` | 托管终端 | [_ARCH.md](desktop/src/terminal/_ARCH.md) |
| `desktop/src-tauri` | Rust 外壳 | [_ARCH.md](desktop/src-tauri/_ARCH.md) |

## 关键数据流

- **账号清单**：窗口 → `bridge.accounts` → Rust `commands::accounts` → `agy-core accounts` → `inventory.snapshot`（账号、是否参与轮换、会员类型、地区码、默认模型、额度、可选模型；`ineligible` 时按需附带 Google `verify_url`）→ 前端 `Account`。
- **刷新额度**：`bridge.startRefresh(force, email?)` → Rust `stream` 启动 `agy-core refresh [--email]`，每行 JSON 转成事件 → 前端 `accounts.handleRefresh`。核心支持全量或单账号探测（传入 `retain_accounts` 保留其余账号缓存），同时经 `cloud_relay` 旁路采集会员类型、地区码与模型标签，结果即时落盘；前端仅对目标账号卡片展示刷新动画。
- **会话**：`bridge.createSession` → Rust `sessions` 在伪终端里运行 `agy-core launch` → 核心选起始账号、确认登录、运行 agy 并监管；终端字节经原始通道直达 xterm，状态变化写入状态文件，由外壳监视并推给窗口。
- **额度用尽**：agy 的 Stop 钩子把事件交给监管器；监管器选出下一个账号、换槽位、用同一个对话 id 重开 agy。细节见 [ACCOUNT_ROTATION_SYSTEM.md](agylib/ACCOUNT_ROTATION_SYSTEM.md)，账号与模型的匹配见 [MODEL_CATALOG_SYSTEM.md](agylib/MODEL_CATALOG_SYSTEM.md)。
- **添加账号**：`bridge.startAddAccount` → `agy-core add-account` 借 agy 自带的 Google 登录；登录链接与结果以事件回到对话框，授权码经 `submitAuthCode` 送入。

## 数据与文件

| 位置 | 内容 | 维护者 |
| --- | --- | --- |
| 钥匙串槽位（服务 `gemini`、账号 `antigravity`）与备份（服务 `gemini-agy-backup`） | agy 当前登录与各账号的登录备份 | `agylib.accounts` |
| `~/Library/Application Support/sparkle/` | 账号列表、手动账号名单、探测用的私有 gemini 目录 | `agylib.roster`、`agylib.probe` |
| `~/.cache/agy-tools/` | 额度缓存、模型清单、槽位锁、槽位归属记录、事件文件、启动日志、操作日志、钩子验证记录、未监管提示的标记、探测用的桩 | `agylib` |
| `~/.cache/agy-tools/app/` | 各会话的状态文件 | `agylib.session_status`、外壳 `status` |
| `~/.gemini/config/hooks.json` | agy 的钩子配置，其中 `agy-auto` 一项是本项目的 | `agylib.hooks` |
| 浏览器 `localStorage`（键前缀 `agy.`） | 上次的启动选择、账号颜色、侧栏宽度、账号折叠/精简状态、终端外观与字号 | 前端 `state/prefs` |

## 核心依赖

- 运行环境：macOS、Python 3.10 及以上、agy（`~/.local/bin/agy`）、系统的 `security` 工具（访问钥匙串）。
- Python 核心：只用标准库。
- 外壳：Tauri 2（对话框与链接插件）、`portable-pty`、`serde_json`、`libc`。
- 前端：React 19、zustand、xterm.js、Vite 与 Vitest。

## 架构约束

- **槽位只在持锁时改写，并且总是还原。** `AccountStore.write_slot` 没有持锁会直接报错；探测、起始与换号都在 `finally` 里还原槽位（换号成功后刻意留给新账号的情形除外），添加账号被打断时由 `recover_slot` 还给原账号。后台工作发现有交互调用方在等就让出。
- **拿不准就不监管、不阻断。** 钩子永远回答 `{}`；无法确认是额度耗尽的错误只提示不换号；模型清单未知的账号不被当作「不支持」。
- **桌面应用不直接接触账号数据。** 外壳只通过 `agy-core` 命令使用核心，自己只监视并清理会话状态文件；前端只经 `bridge` 使用后端，Tauri 的 JS API 只出现在 `bridge`。
- **规则放在 `domain`。** `domain` 不依赖 React、状态与后端，因此额度、模型与会话的规则可以脱离界面测试；Python 与前端对「账号能否运行某模型」的判定一致（见 [MODEL_CATALOG_SYSTEM.md](agylib/MODEL_CATALOG_SYSTEM.md)）。
- **面向用户的文字是写给用户的。** 核心的 `UserFacingError` 把给用户看的话与给日志的细节分开，核心可能展示给用户的文字由 `test_user_copy.py` 检查措辞。
- **测试碰不到真实 agy。** `tests/__init__.py` 把探测用的 agy 指向不存在的路径，用到真实 agy 的 `e2e_*.py` 需要手动运行。
- **工程规范由工具把关。** ruff（含 `RUF`、`UP`、`B` 等规则）与 mypy（`strict`、`disallow_any_explicit`）；ESLint（`strictTypeChecked`，禁用 `any`）与 `tsc` 严格模式；clippy 的 `all`。单个文件不超过 400 行是团队约定，由人把关。
