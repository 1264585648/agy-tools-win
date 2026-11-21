# terminal — 终端

> 整体架构：[ARCHITECTURE.md](../../../ARCHITECTURE.md) · 上级模块：[desktop/src — 前端](../_ARCH.md)

## 架构概述

xterm 终端：每个会话一个托管实例放在 React 之外，外观与尺寸估算与之配套。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `geometry.ts` | 辅助 | 终端尺寸估算。在首次布局之前估算终端的字符行列，让会话以接近正确的尺寸启动。 | ✅ |
| `managed.test.ts` | 测试 | 托管终端与终端注册表。 | — |
| `managed.ts` | 核心 | 托管终端。每个会话一个 xterm 实例并放在 React 之外，使视图出现前的输出与后台会话的滚动内容都不丢失。 | ✅ |
| `theme.ts` | 辅助 | 终端外观。终端的字体与配色；两种外观下终端都保持深色。 | ✅ |

## 模块依赖

- 依赖：无
- 被依赖：[`desktop/src/components`](../components/_ARCH.md)、[`desktop/src/state`](../state/_ARCH.md)、[`desktop/src/test`](../test/_ARCH.md)
- 外部库：`@xterm/addon-fit`、`@xterm/addon-web-links`、`@xterm/xterm`
