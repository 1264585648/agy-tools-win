# components — 界面

> 整体架构：[ARCHITECTURE.md](../../../ARCHITECTURE.md) · 上级模块：[desktop/src — 前端](../_ARCH.md)

## 架构概述

侧栏、舞台与会话相关组件；对话框在 dialogs，通用控件在 ui。
组件读取 state 与 domain；添加账号、选择目录、退出、启用钩子与重试启动这几个一次性动作直接取 bridge。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `AccountRow.tsx` | 核心 | 账号行。侧栏里的一个账号：高亮当前激活会话所用账号与运行中呼吸点、两个家族各自的 5 小时与每周额度和重置倒计时；不能用的账号只说明原因。 | ✅ |
| `AccountsPanel.test.tsx` | 测试 | 侧栏账号概览：各家族各窗口的额度与重置倒计时、悬停信息、不可用与数据较旧的说明、刷新与进入账号管理。 | — |
| `AccountsPanel.tsx` | 核心 | 账号概览。侧栏底部：默认收起为单行摘要栏，展开后列出两个家族的额度详情与数据新鲜度，可刷新额度、进入账号管理；没有账号时引导添加。 | ✅ |
| `BootScreen.tsx` | 辅助 | 启动画面。启动中显示等待；被阻止时显示原因与重试按钮。 | ✅ |
| `DialogHost.tsx` | 核心 | 对话框宿主。把对话框栈渲染成叠放的对话框，只有最上面一个可用。 | ✅ |
| `EmptyStage.tsx` | 辅助 | 空状态引导。没有会话时的引导：没有账号就引导添加，否则引导新建会话。 | ✅ |
| `HookBanner.tsx` | 辅助 | 钩子横幅。自动轮换依赖的钩子没有就位时，提示并提供一键启用。 | ✅ |
| `SessionBanner.tsx` | 核心 | 会话提示条。会话额度用完、启动失败或已结束时的提示与可采取的动作（换账号继续、重试、继续对话）。 | ✅ |
| `SessionHeader.tsx` | 核心 | 会话标题栏。当前会话的标题栏：标题、运行状态徽章、目录、可点击换号续接的账号标签与模型，以及关闭按钮。 | ✅ |
| `SessionList.tsx` | 核心 | 会话列表。侧栏里的会话列表：账号头像、会话标题、状态徽章、目录与账号模式，可切换与关闭。 | ✅ |
| `SessionStateBadge.tsx` | 核心 | 会话状态徽章。呈现启动、执行、待输入、换号、耗尽、失败与停止状态；侧栏紧凑模式仅显示动效与圆点，主标题栏显示完整文字徽章。 | ✅ |
| `Sidebar.tsx` | 核心 | 侧栏。左侧栏：新建会话按钮、会话列表、账号概览、底部版本与关于入口，以及拖拽调节宽度分隔条。 | ✅ |
| `Stage.tsx` | 核心 | 舞台。右侧主区域：钩子横幅、当前会话的标题与提示，以及全部会话的终端（仅当前可见）；空时显示引导。 | ✅ |
| `TerminalHost.test.tsx` | 测试 | 终端视图：落位与键盘焦点、后台终端、查找、回到底部、右键菜单与外观适配。 | — |
| `TerminalHost.tsx` | 核心 | 终端视图。显示一个会话的终端，提供查找、回到底部、清屏、右键菜单与外观适配；隐藏的会话保持尺寸，因此保持正确的行列。 | ✅ |
| `TerminalContextMenu.tsx` | 辅助 | 终端右键菜单。提供复制、粘贴、全选、查找与清屏快捷操作。 | ✅ |
| `TerminalSearchBar.tsx` | 辅助 | 终端查找条。悬浮于终端右上角，支持关键字检索、上下匹配跳转与 Esc 归还焦点。 | ✅ |
| `TrayPopover.test.tsx` | 测试 | 状态栏悬浮卡片：槽位与额度展示、折叠交互及共享冷却的按需自动刷新。 | — |
| `TrayPopover.tsx` | 核心 | 状态栏悬浮卡片。展示当前槽位、账号额度与重置倒计时，并在开启且冷却与缓存到期时按需刷新。 | ✅ |
| `dialogs/` | 子模块 | dialogs — 对话框。新建会话、账号管理、添加账号与确认对话框，以及它们的字段与流程。 | [_ARCH.md](dialogs/_ARCH.md) |
| `ui/` | 子模块 | ui — 通用控件。不含业务规则的通用控件：按钮、对话框外壳、图标、开关、额度条、头像、徽标与提示。 | [_ARCH.md](ui/_ARCH.md) |

## 模块依赖

- 依赖：[`desktop/src/bridge`](../bridge/_ARCH.md)、[`desktop/src/components/dialogs`](dialogs/_ARCH.md)、[`desktop/src/components/ui`](ui/_ARCH.md)、[`desktop/src/domain`](../domain/_ARCH.md)、[`desktop/src/state`](../state/_ARCH.md)、[`desktop/src/terminal`](../terminal/_ARCH.md)
- 被依赖：[`desktop/src`](../_ARCH.md)
- 外部库：`react`
