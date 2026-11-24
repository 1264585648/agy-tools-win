# domain — 领域规则

> 整体架构：[ARCHITECTURE.md](../../../ARCHITECTURE.md) · 上级模块：[desktop/src — 前端](../_ARCH.md)

## 架构概述

纯函数与类型：额度与健康度、账号模型清单、新会话的候选与模型选项、会话阶段、Gemini 4 判定与文案格式化。
不依赖 React 与后端，因此规则可以脱离界面单独测试。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `catalog.test.ts` | 测试 | 账号模型清单判定。 | — |
| `catalog.ts` | 核心 | 账号模型清单判定。判断账号能否运行某个模型；清单未知（桥未回报）时不下结论。 | ✅ |
| `format.test.ts` | 测试 | 重置时间、时长（含紧凑写法）、数据新鲜度与路径文案。 | — |
| `format.ts` | 辅助 | 文案格式化。把原始值变成界面上的中文短语：重置时间、时长、路径与账号名。 | ✅ |
| `gemini4.test.ts` | 测试 | Gemini 4 的模型、账号与数量判定。 | — |
| `gemini4.ts` | 核心 | Gemini 4 支持判定。由账号的模型清单判断是否支持 Gemini 4；清单未知时回答 null。 | ✅ |
| `modelChoices.test.ts` | 测试 | 新会话的候选账号与模型选项。 | — |
| `modelChoices.ts` | 核心 | 新会话候选与模型选项。按所选账号（或自动轮换的参与者）算出新会话的候选账号与模型选项，并统计每个模型有几个账号提供。 | ✅ |
| `palette.test.ts` | 测试 | 账号配色的分配与读取。 | — |
| `palette.ts` | 辅助 | 账号配色。给每个账号一个固定颜色，会话与额度条处处一致。 | ✅ |
| `quota.test.ts` | 测试 | 额度读取、健康度、自动选号与自动刷新门控。 | — |
| `quota.ts` | 核心 | 额度读取与自动选号。读取账号还剩多少额度与健康度、计算自动刷新冷却与缓存到期，并选出自动轮换会话应开始的账号（只考虑能运行所选模型的账号）。 | ✅ |
| `region.test.ts` | 测试 | 账号地区判定与国家页面地址。 | — |
| `region.ts` | 核心 | 账号地区。Google 对账号所在地区的判定，以及 Google 自己说明所属国家的页面地址。 | ✅ |
| `session.test.ts` | 测试 | 会话阶段、运行态展示、标题兜底、当前账号与模式文案。 | — |
| `session.ts` | 核心 | 会话状态语义。会话对用户呈现的状态：生命周期阶段、执行中/待输入/已停止语义、标题兜底与当前账号。 | ✅ |
| `tier.test.ts` | 测试 | 会员类型判定。 | — |
| `tier.ts` | 核心 | 会员类型。根据 Cloud Code 返回的 tier 信息识别 Ultra / Pro / Free 订阅等级。 | ✅ |
| `types.ts` | 核心 | 领域类型。账号、额度、模型、会话与健康检查的数据形状，与核心的 JSON 一致。 | ✅ |

## 模块依赖

- 依赖：无
- 被依赖：[`desktop/src/bridge`](../bridge/_ARCH.md)、[`desktop/src/components`](../components/_ARCH.md)、[`desktop/src/components/dialogs`](../components/dialogs/_ARCH.md)、[`desktop/src/components/ui`](../components/ui/_ARCH.md)、[`desktop/src/state`](../state/_ARCH.md)
