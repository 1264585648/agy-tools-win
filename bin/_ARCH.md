# bin — 命令行入口

> 整体架构：[ARCHITECTURE.md](../ARCHITECTURE.md) · 上级模块：[agy-tools 仓库根](../_ARCH.md)

## 架构概述

把仓库根放进 sys.path 后转交 agylib 的命令行入口；桌面应用也打包其中的 agy-core。
两个 sh 脚本是 agy 的钩子；guard 钩子在每次模型调用前运行，所以只做最少的事。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `agy-auto` | 核心 | agy-auto 启动脚本。用户在终端运行的入口：转交 agylib.cli_auto；带 --guard 时只走 guard，避免为每次模型调用导入监管器。 | ✅ |
| `agy-auto-guard` | 核心 | PreInvocation 钩子脚本。已受监管或有意放行的会话直接回答 {}，其余转交 agy-auto --guard 做一次性提示。 | ✅ |
| `agy-auto-hook` | 核心 | Stop 钩子脚本。把事件载荷交给启动该 agy 的监管器，并始终回答 {}，不改变 agy 自身行为。 | ✅ |
| `agy-core` | 核心 | agy-core 启动脚本。桌面应用调用的核心入口：先检查 Python 版本，再转交 agylib.cli_core。 | ✅ |
| `agy-use` | 辅助 | agy-use 启动脚本。转交 agylib.cli_account.use_main，切换当前登录的 agy 账号。 | ✅ |
| `agy-who` | 辅助 | agy-who 启动脚本。转交 agylib.cli_account.who_main，打印当前登录的 agy 账号。 | ✅ |
| `agyq` | 辅助 | agyq 启动脚本。转交 agylib.cli_quota.main，显示所有账号的额度概览。 | ✅ |

## 模块依赖

- 依赖：[`agylib`](../agylib/_ARCH.md)
- 被依赖：无
- 外部库：无，只用 Python 标准库
