# state — 状态

> 整体架构：[ARCHITECTURE.md](../../../ARCHITECTURE.md) · 上级模块：[desktop/src — 前端](../_ARCH.md)

## 架构概述

zustand 状态仓库（界面、账号、会话）与用户命令、后端接线、本地偏好。
状态经 bridge 与后端交互，规则委托给 domain。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `accounts.test.ts` | 测试 | 账号状态：加载、轮换开关、移除、国家页面与额度刷新（含活跃门控与让路重试）。 | — |
| `accounts.ts` | 核心 | 账号状态。账号快照、账号颜色、窗口活跃检测与额度刷新门控；刷新、轮换开关、移除账号都经桥完成。 | ✅ |
| `commands.test.ts` | 测试 | 用户命令：启动、关闭、退出、续接与菜单。 | — |
| `commands.ts` | 核心 | 用户命令。菜单、快捷键与界面按钮触发的动作：新建、续接与关闭会话，打开对话框，退出确认。 | ✅ |
| `prefs.ts` | 辅助 | 本地偏好。用 localStorage 记住上次的启动选择、账号颜色、侧栏宽度、账号折叠/精简状态、上次会话列表与终端外观/字号；读不出来就用默认值，绝不阻止应用启动。 | ✅ |
| `sessions.test.ts` | 测试 | 会话状态：启动、终端链接、关闭、切换、持久化与重启恢复，以及自动轮换会话的账号变化。 | — |
| `sessions.ts` | 核心 | 会话状态。会话列表与当前会话：启动、切换、关闭、持久化与重启按需恢复，应用后端汇报的状态与结束，并为每个会话保留一个终端。 | ✅ |
| `ui.ts` | 核心 | 界面状态。对话框栈、提示条、启动状态与舞台尺寸。 | ✅ |
| `useNow.ts` | 辅助 | 当前时间钩子。按间隔刷新的当前时间，让「5 分钟前」与倒计时保持准确。 | ✅ |
| `wiring.test.ts` | 测试 | 后端接线：启动、钩子修复、事件订阅与额度定时器。 | — |
| `wiring.ts` | 核心 | 后端接线。连接应用与后端：订阅事件、启动检查、前台活跃窗口额度定时与回归刷新及钩子修复。 | ✅ |

## 模块依赖

- 依赖：[`desktop/src/bridge`](../bridge/_ARCH.md)、[`desktop/src/domain`](../domain/_ARCH.md)、[`desktop/src/terminal`](../terminal/_ARCH.md)
- 被依赖：[`desktop/src`](../_ARCH.md)、[`desktop/src/components`](../components/_ARCH.md)、[`desktop/src/components/dialogs`](../components/dialogs/_ARCH.md)、[`desktop/src/components/ui`](../components/ui/_ARCH.md)、[`desktop/src/test`](../test/_ARCH.md)
- 外部库：`react`、`zustand`
