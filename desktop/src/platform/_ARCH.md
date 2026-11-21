# platform — 平台适配

> 整体架构：[ARCHITECTURE.md](../../../ARCHITECTURE.md) · 上级模块：[desktop/src — 前端](../_ARCH.md)

## 架构概述

弥补运行环境的缺陷：macOS 触控板上颠倒的按下与抬起。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `swappedClicks.test.ts` | 测试 | 颠倒的按下与抬起补发点击，其余事件不受影响。 | — |
| `swappedClicks.ts` | 辅助 | 触控板点击修复。macOS 触控板上极快的轻点有时以「先抬起后按下」到达页面，不会成为点击；这里补发应有的点击。 | ✅ |

## 模块依赖

- 依赖：无
- 被依赖：[`desktop/src`](../_ARCH.md)
