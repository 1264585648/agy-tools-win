# desktop/src-tauri — Rust 外壳

> 整体架构：[ARCHITECTURE.md](../../ARCHITECTURE.md) · 上级模块：[desktop — 桌面应用](../_ARCH.md)

## 架构概述

Tauri 应用外壳：窗口、菜单、权限，以及在伪终端里运行 agy-core launch 的终端会话。
Python 核心与 agylib 随应用打包，外壳通过 agy-core 命令使用它，不直接读写账号数据。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `Cargo.lock` | 配置 | Rust 依赖锁定。 | — |
| `Cargo.toml` | 配置 | Rust 包配置：依赖、发布构建参数与 clippy 规则。 | — |
| `build.rs` | 辅助 | 构建脚本：交给 tauri_build。 | — |
| `capabilities/default.json` | 配置 | 主窗口的权限：核心权限、拖动、聚焦、目录选择，以及只许打开 http(s) 链接。 | — |
| `icons/128x128.png` | 资源 | 应用图标。 | — |
| `icons/128x128@2x.png` | 资源 | 应用图标。 | — |
| `icons/32x32.png` | 资源 | 应用图标。 | — |
| `icons/icon.icns` | 资源 | 应用图标。 | — |
| `icons/icon.ico` | 资源 | 应用图标。 | — |
| `icons/icon.png` | 资源 | 应用图标。 | — |
| `tauri.conf.json` | 配置 | 应用与窗口设置、安全策略，以及打包进应用的 Python 核心（bin/agy-core 与 agylib/*.py）。 | — |
| `src/` | 子模块 | src — Rust 源码。commands 是窗口能调用的全部命令；它把短命令交给 core，流式任务交给 stream，终端会话交给 sessions。 | [_ARCH.md](src/_ARCH.md) |
| `tests/` | 子模块 | tests — Rust 集成测试。把窗口权限与窗口设置当数据检查，防止配置看似通过构建、运行时却失效。 | [_ARCH.md](tests/_ARCH.md) |

## 模块依赖

- 其他：运行时通过 `agy-core` 命令使用 Python 核心（agylib），应用打包时把 `bin/agy-core` 与 `agylib/*.py` 放进应用包。
