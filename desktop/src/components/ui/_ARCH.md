# ui — 通用控件

> 整体架构：[ARCHITECTURE.md](../../../../ARCHITECTURE.md) · 上级模块：[components — 界面](../_ARCH.md)

## 架构概述

不含业务规则的通用控件：按钮、对话框外壳、图标、开关、额度条、头像、徽标与提示。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `Avatar.tsx` | 辅助 | 账号头像。账号邮箱的首字母，底色取自该账号的固定颜色。 | ✅ |
| `BrandMark.tsx` | 辅助 | 应用品牌徽标。与桌面图标同源的「黑曜石轨道星芒」矢量标志，用于空状态引导等品牌展示位。 | ✅ |
| `Button.tsx` | 辅助 | 按钮。统一样式的按钮。 | ✅ |
| `Dialog.test.tsx` | 测试 | 对话框外壳：焦点的进入与归还、Tab 循环、点击外部关闭，以及必须先完成时不可关闭。 | — |
| `Dialog.tsx` | 辅助 | 对话框外壳。统一的对话框外壳：标题、页脚、Esc 与点击外部关闭、叠放时下层不可操作。 | ✅ |
| `Gemini4Badge.tsx` | 辅助 | Gemini 4 徽标。账号是否支持 Gemini 4 的标记，所有账号出现处外观一致；未知时不显示。 | ✅ |
| `Icon.tsx` | 辅助 | 图标。界面用到的全部图标。 | ✅ |
| `QuotaBar.tsx` | 辅助 | 额度条。按剩余百分比与状态着色的额度条。 | ✅ |
| `Spinner.tsx` | 辅助 | 加载指示。加载中的转圈。 | ✅ |
| `Switch.tsx` | 辅助 | 开关。带无障碍标签的开关。 | ✅ |
| `TierBadge.tsx` | 辅助 | 会员等级徽标。账号订阅等级（Ultra / Pro / Free）的统一标记，所有账号出现处外观一致；未知时不显示。 | ✅ |
| `Toasts.tsx` | 辅助 | 轻提示列表。显示界面状态里的轻提示，点击即可关闭。 | ✅ |

## 模块依赖

- 依赖：[`desktop/src/domain`](../../domain/_ARCH.md)、[`desktop/src/state`](../../state/_ARCH.md)
- 被依赖：[`desktop/src`](../../_ARCH.md)、[`desktop/src/components`](../_ARCH.md)、[`desktop/src/components/dialogs`](../dialogs/_ARCH.md)
- 外部库：`react`
