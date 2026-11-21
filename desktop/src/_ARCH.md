# desktop/src — 前端

> 整体架构：[ARCHITECTURE.md](../../ARCHITECTURE.md) · 上级模块：[desktop — 桌面应用](../_ARCH.md)

## 架构概述

React + zustand 前端：领域规则（domain）、状态（state）、界面（components）、后端桥（bridge）与终端（terminal）。
界面只经 bridge 的接口使用后端；Tauri 窗口里用真实桥，普通浏览器里用模拟桥。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `App.test.tsx` | 测试 | 应用：启动、会话、菜单与窗口、点击。 | — |
| `App.tsx` | 核心 | 应用根组件。按启动状态显示启动画面或主界面（侧栏、舞台、对话框、提示条），并接上后端事件、额度定时器、⌘1…⌘9 会话快捷键与触控板点击修复。 | ✅ |
| `main.tsx` | 辅助 | 前端入口。加载样式并把 App 挂到页面根节点。 | ✅ |
| `bridge/` | 子模块 | bridge — 后端桥。前端对后端的唯一出口：接口（types）、Tauri 实现（tauri）与浏览器里的模拟实现（mock、mock-data）。 | [_ARCH.md](bridge/_ARCH.md) |
| `components/` | 子模块 | components — 界面。侧栏、舞台与会话相关组件；对话框在 dialogs，通用控件在 ui。 | [_ARCH.md](components/_ARCH.md) |
| `domain/` | 子模块 | domain — 领域规则。纯函数与类型：额度与健康度、账号模型清单、新会话的候选与模型选项、会话阶段、Gemini 4 判定与文案格式化。 | [_ARCH.md](domain/_ARCH.md) |
| `platform/` | 子模块 | platform — 平台适配。弥补运行环境的缺陷：macOS 触控板上颠倒的按下与抬起。 | [_ARCH.md](platform/_ARCH.md) |
| `state/` | 子模块 | state — 状态。zustand 状态仓库（界面、账号、会话）与用户命令、后端接线、本地偏好。 | [_ARCH.md](state/_ARCH.md) |
| `styles/` | 子模块 | styles — 样式。全局 CSS，由 main.tsx 按顺序引入：先设计变量与基础，再通用控件，最后各区域。 | [_ARCH.md](styles/_ARCH.md) |
| `terminal/` | 子模块 | terminal — 终端。xterm 终端：每个会话一个托管实例放在 React 之外，外观与尺寸估算与之配套。 | [_ARCH.md](terminal/_ARCH.md) |
| `test/` | 子模块 | test — 前端测试支撑。Vitest 的全局准备、模拟后端的安装与重置、终端替身，以及新建会话对话框测试共用的准备。 | [_ARCH.md](test/_ARCH.md) |

## 模块依赖

- 依赖：[`desktop/src/bridge`](bridge/_ARCH.md)、[`desktop/src/components`](components/_ARCH.md)、[`desktop/src/components/ui`](components/ui/_ARCH.md)、[`desktop/src/platform`](platform/_ARCH.md)、[`desktop/src/state`](state/_ARCH.md)
- 被依赖：无
- 外部库：`react`、`react-dom`
