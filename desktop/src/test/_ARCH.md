# test — 前端测试支撑

> 整体架构：[ARCHITECTURE.md](../../../ARCHITECTURE.md) · 上级模块：[desktop/src — 前端](../_ARCH.md)

## 架构概述

Vitest 的全局准备、模拟后端的安装与重置、终端替身，以及新建会话对话框测试共用的准备。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `fakeTerminal.ts` | 辅助 | ManagedTerminal 的替身，记录写入与创建的终端。 | — |
| `harness.ts` | 辅助 | 把模拟后端装成应用的后端，并让应用回到全新启动的状态。 | — |
| `newSessionDialog.tsx` | 辅助 | 新建会话对话框测试共用的准备与查询。 | — |
| `setup.ts` | 辅助 | Vitest 的全局准备：jsdom 缺少的画布、媒体查询与尺寸观察器的替身。 | — |

## 模块依赖

- 依赖：[`desktop/src/bridge`](../bridge/_ARCH.md)、[`desktop/src/components/dialogs`](../components/dialogs/_ARCH.md)、[`desktop/src/state`](../state/_ARCH.md)、[`desktop/src/terminal`](../terminal/_ARCH.md)
- 被依赖：无
- 外部库：`@testing-library/react`、`@testing-library/user-event`、`vitest`
