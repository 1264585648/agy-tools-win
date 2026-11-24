# dialogs — 对话框

> 整体架构：[ARCHITECTURE.md](../../../../ARCHITECTURE.md) · 上级模块：[components — 界面](../_ARCH.md)

## 架构概述

新建会话、账号管理、添加账号与确认对话框，以及它们的字段与流程。
新建会话把账号与模型的兼容规则交给 domain，保证只能开始合法的会话。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `AboutDialog.test.tsx` | 测试 | 关于应用：从侧栏入口打开、版本与作者署名展示、GitHub / X 外链打开与关闭。 | — |
| `AboutDialog.tsx` | 辅助 | 关于应用对话框。展示应用版本、作者署名、开源协议与可直达浏览器打开的 GitHub / X 入口。 | ✅ |
| `AccountCard.tsx` | 核心 | 账号卡片。一个账号的卡片：登录方式、会员类型（Ultra/Pro/Free）与地区码、Gemini 4 标记、各家族额度、轮换开关、重新登录与移除。 | ✅ |
| `AccountChoice.tsx` | 核心 | 账号选择。新会话的账号单选：自动轮换，或指定一个账号（展示会员类型与 Gemini 4 标记）；不支持所选模型的账号不可选并说明原因。 | ✅ |
| `AccountsDialog.test.tsx` | 测试 | 账号管理：账号卡片（登录类型、额度、账号自己可用的模型、Gemini 4、地区）、轮换开关、移除确认与刷新。 | — |
| `AccountsDialog.tsx` | 核心 | 账号管理对话框。账号卡片列表、立即刷新额度与添加账号入口。 | ✅ |
| `AddAccountDialog.test.tsx` | 测试 | 添加账号：登录流程、浏览器打不开时的处理、取消，以及在对话框栈里的行为。 | — |
| `AddAccountDialog.tsx` | 核心 | 添加账号对话框。引导用浏览器登录 Google：展示登录链接、接收授权码并报告结果。 | ✅ |
| `ConfirmDialogs.tsx` | 辅助 | 确认对话框。结束会话与退出应用前的确认。 | ✅ |
| `DirectoryField.tsx` | 辅助 | 目录选择。新会话的工作目录：手输、系统目录选择器与最近用过的目录；目录固定时只读。 | ✅ |
| `ModelField.tsx` | 核心 | 模型选择。新会话的模型下拉：按家族分组，标注模型状态标签（即将下线/新）与有几个账号提供，并提示当前默认模型及额度的影响；模型固定时只显示它的名字。 | ✅ |
| `NewSessionDialog.models.test.tsx` | 测试 | 新建会话的模型选择：按账号清单提供选项、共享额度提示、账号不支持时回退默认模型，以及清单未知时的处理。 | — |
| `NewSessionDialog.test.tsx` | 测试 | 新建会话：目录与账号的选择与限制、记住上次的选择、启动失败可重试，以及换账号续接对话。 | — |
| `NewSessionDialog.tsx` | 核心 | 新建会话对话框。选目录、账号与模型后开始会话；也支持从历史对话继续或换个账号续接。保证所选账号与模型相互兼容后才允许开始。 | ✅ |
| `RecentConversationPicker.tsx` | 辅助 | 历史对话选择器。在新建会话对话框里列出最近的历史对话供搜索与续接。 | ✅ |
| `useAddAccountFlow.ts` | 核心 | 添加账号流程。一次添加账号尝试：启动、跟随事件、被放弃时取消。 | ✅ |

## 模块依赖

- 依赖：[`desktop/src/bridge`](../../bridge/_ARCH.md)、[`desktop/src/components/ui`](../ui/_ARCH.md)、[`desktop/src/domain`](../../domain/_ARCH.md)、[`desktop/src/state`](../../state/_ARCH.md)
- 被依赖：[`desktop/src/components`](../_ARCH.md)、[`desktop/src/test`](../../test/_ARCH.md)
- 外部库：`react`
