# tests — Rust 集成测试

> 整体架构：[ARCHITECTURE.md](../../../ARCHITECTURE.md) · 上级模块：[desktop/src-tauri — Rust 外壳](../_ARCH.md)

## 架构概述

把窗口权限与窗口设置当数据检查，防止配置看似通过构建、运行时却失效。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `capabilities.rs` | 测试 | 主窗口的权限（以数据形式检查）：打开链接必须带 URL 范围。 | — |
| `window.rs` | 测试 | 主窗口的设置（以数据形式检查）：首次点击要能传到页面。 | — |

## 模块依赖

- 依赖：无
- 被依赖：无
- 外部库：`serde_json`
- 其他：把 `capabilities/default.json` 与 `tauri.conf.json` 当数据读取，不依赖 src 中的代码。
