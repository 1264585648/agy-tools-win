# bridge — 后端桥

> 整体架构：[ARCHITECTURE.md](../../../ARCHITECTURE.md) · 上级模块：[desktop/src — 前端](../_ARCH.md)

## 架构概述

前端对后端的唯一出口：接口（types）、Tauri 实现（tauri）与浏览器里的模拟实现（mock、mock-data）。
index 只加载一个：Tauri 窗口里用真实桥，否则用模拟桥。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `index.ts` | 核心 | 后端桥入口。只加载一个后端桥：Tauri 窗口里用真实桥，普通浏览器里用模拟桥。 | ✅ |
| `mock-data.ts` | 辅助 | 模拟桥样例数据。模拟桥使用的账号、额度与模型清单样例，形状与核心的回答一致。 | ✅ |
| `mock.ts` | 辅助 | 模拟后端桥。在普通浏览器里预览界面、也供测试使用的模拟后端：账号、额度刷新、添加账号与会话（输入 /exhaust、/fail、/exit 演示结局）。 | ✅ |
| `tauri.ts` | 核心 | Tauri 后端桥。把桥接口映射到 Tauri 的命令与事件，失败统一成用户能读懂的句子。 | ✅ |
| `types.ts` | 核心 | 后端桥接口。前端对后端的全部要求：命令、流式事件与订阅；真实桥与模拟桥都实现它。 | ✅ |

## 模块依赖

- 依赖：[`desktop/src/domain`](../domain/_ARCH.md)
- 被依赖：[`desktop/src`](../_ARCH.md)、[`desktop/src/components`](../components/_ARCH.md)、[`desktop/src/components/dialogs`](../components/dialogs/_ARCH.md)、[`desktop/src/state`](../state/_ARCH.md)、[`desktop/src/test`](../test/_ARCH.md)
- 外部库：`@tauri-apps/api`、`@tauri-apps/plugin-dialog`、`@tauri-apps/plugin-opener`
