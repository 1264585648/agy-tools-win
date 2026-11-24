# agy-tools 仓库根

> 整体架构：[ARCHITECTURE.md](ARCHITECTURE.md)

## 架构概述

agy 管家：Antigravity CLI（agy）的多账号工具，由 Python 核心 agylib 与 Tauri 桌面应用 desktop 组成。
命令行入口在 bin，测试在 tests；整体架构见 ARCHITECTURE.md。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `.gitignore` | 配置 | 忽略的生成物、缓存与个人规则文件。 | — |
| `.github/` | 配置 | GitHub Actions CI 工作流配置（Python 与桌面端检查）。 | — |
| `ARCHITECTURE.md` | 文档 | 整体架构：三层构成、模块导航、关键数据流、数据与文件、核心依赖与架构约束。 | — |
| `LICENSE` | 文档 | MIT 开源协议。 | — |
| `README.md` | 文档 | 仓库说明：界面预览、核心特性、环境要求、快速安装与常用命令。 | — |
| `assets/` | 资源 | 仓库文档使用的界面预览截图。 | — |
| `install.sh` | 脚本 | 一键安装脚本：默认下载安装预编译桌面应用到 `/Applications`，支持 `--build` 源码编译与 `--cli` 可选命令行安装。 | — |
| `pyproject.toml` | 配置 | Python 项目配置：版本要求、ruff 与 mypy 的规则。 | — |
| `agylib/` | 子模块 | agylib — Python 核心。只用标准库：账号槽位与额度、每账号模型清单、会话监管与换号、钩子与命令行。 | [_ARCH.md](agylib/_ARCH.md) |
| `bin/` | 子模块 | bin — 命令行入口。把仓库根放进 sys.path 后转交 agylib 的命令行入口；桌面应用也打包其中的 agy-core。 | [_ARCH.md](bin/_ARCH.md) |
| `desktop/` | 子模块 | desktop — 桌面应用。Tauri v2 桌面应用：React 前端（src）经 Tauri 命令与事件使用 Rust 外壳（src-tauri），外壳再驱动 Python 核心。 | [_ARCH.md](desktop/_ARCH.md) |
| `tests/` | 子模块 | tests — Python 测试。unittest 测试：agylib 的单元与进程级测试、对脚本化假 agy 的监管器测试、对真实输出的夹具测试。 | [_ARCH.md](tests/_ARCH.md) |

## 模块依赖

- 其他：本目录没有代码；模块之间的依赖方向见 [ARCHITECTURE.md](ARCHITECTURE.md)。
