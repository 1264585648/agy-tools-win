# 账号轮换方案

> 整体架构：[ARCHITECTURE.md](../ARCHITECTURE.md) · 所在模块：[agylib](_ARCH.md) · 相关方案：[MODEL_CATALOG_SYSTEM.md](MODEL_CATALOG_SYSTEM.md)

## 设计目标

- **额度用完时不中断工作。** agy 启动时一次性读取登录，运行中的会话无法换号；所以由监管器作为 agy 的父进程，在额度用尽时停掉 agy，换账号后用同一个对话 id 重新打开并发送「继续」。
- **固定账号的会话不被悄悄换号。** 会话固定在某个账号上时，额度用尽只提示，不绕开。
- **不改变 agy 自身的行为。** 钩子永远回答 `{}`；拿不准的情形一律当作「不监管」，agy 和原来一样运行。
- **槽位总是被还回去。** 切换账号靠改写 agy 读取登录的钥匙串槽位，任何一条路径结束时槽位都要回到应有的账号。

## 系统架构

```mermaid
flowchart TB
    subgraph app["桌面应用（desktop）"]
        win["窗口"] --> rs["Rust sessions<br/>伪终端 + 状态文件监视"]
    end
    rs -->|"agy-core launch"| core["cli_core._launch"]
    cli["终端里的 agy-auto"] --> auto["cli_auto._launch"]
    core --> sup["Supervisor"]
    auto --> sup
    sup --> agyp["AgyProcess<br/>agy 子进程"]
    agyp -->|"Stop 事件"| hook["bin/agy-auto-hook"]
    hook -->|"AGY_AUTO_EVENTS 文件"| tail["EventTail → classify"]
    tail --> sup
    sup -->|"额度耗尽"| pick["selection.pick_account<br/>逐个实时探测"]
    pick --> probe["probe + refresh.probe_token"]
    sup --> store["AccountStore<br/>钥匙串槽位 + 跨进程锁"]
    probe --> store
    sup --> status["SessionStatus 状态文件"]
    status --> rs
```

## 核心组件

| 组件 | 位置 | 职责 |
| --- | --- | --- |
| `AccountStore` | [accounts.py](accounts.py) | 槽位、各账号的登录备份、跨进程槽位锁 |
| `query_usage` / `run_agy` | [probe.py](probe.py) | 在槽位登录的账号下运行 `agy -p /usage` |
| `AccountQuota` / `parse_usage` | [quota.py](quota.py) | 额度的数据结构与报告解析 |
| `UsageCache` | [usage_cache.py](usage_cache.py) | 每个账号的探测结果、新鲜度与失败时的展示 |
| `retry_delay` | [backoff.py](backoff.py) | 连续失败后的等待时间，额度探测与清单获取共用 |
| `refresh_stale` | [refresh.py](refresh.py) | 逐账号探测过期的额度（同时按需取模型清单） |
| `classify` / `EventTail` | [events.py](events.py) | 解析 Stop 事件并判定是否额度耗尽 |
| `hooks` | [hooks.py](hooks.py) | 安装与检查 Stop 与 PreInvocation 钩子 |
| `Supervisor` | [supervisor.py](supervisor.py) | 监管一个会话：判定、换号、续接、止损 |
| `AgyProcess` | [agy_process.py](agy_process.py) | agy 子进程的启动、停止与善后 |
| `pick_account` / `Need` | [selection.py](selection.py) | 额度耗尽后选出下一个账号 |
| `choose_account` / `Anchor` | [launch.py](launch.py) | 会话的起始账号与登录确认 |
| `SessionStatus` | [session_status.py](session_status.py) | 把会话状态写成桌面应用监视的文件 |

## 技术细节

### 钥匙串槽位与锁

- agy 从钥匙串的槽位（服务 `gemini`、账号 `antigravity`）读取登录；每个账号的登录另存一份备份（服务 `gemini-agy-backup`、账号为邮箱）。换号就是把备份写进槽位。
- 改动槽位前必须持有跨进程锁（`AccountStore.locked`），内核会在持有者死亡时释放它。交互式的调用方（启动、换号）在门上排队；后台调用方（额度刷新）在门被占用时不取锁，运行中发现有人在等（`contended`）就让出，已得到的结果保留，稍后重来。
- 探测在槽位里放入某个账号的登录，结束时一定还原。

### 额度探测与缓存

- `run_agy` 在私有的 gemini 目录下运行 agy，把 `open` 换成会拦截 Google 登录页的桩：token 刷新失败时 agy 会退回浏览器登录并无限等待，桩把它变成立刻可识别的信号。独立会话，结束时杀整个进程组。超时 25 秒（`PROBE_TIMEOUT_SECONDS`）。结局是 `exited`、`oauth_prompt`、`timeout` 或 `yielded`（调用方要求提前停止，不说明账号状况）。
- 额度分四个桶：`gw`、`g5`（Gemini 家族的每周与 5 小时）、`cw`、`c5`（Claude 家族的每周与 5 小时）。agy 报告里的分组按名字归属：含 gemini 的归 `gemini`，其余归 `claude`（`family_of_group`）；分组描述里列出的模型就是共享该家族额度的模型（`members`）。家族里另有不列出模型的分组，说明某些模型有独立额度，这些行照常展示，但不顶替整个家族的桶（`separate`）。
- 会话模型的家族由 `selection.family_of` 判定：含 gemini 属于 `gemini`，含 claude 或 gpt 属于 `claude`，其余未知（`None`）。
- 缓存按账号保存每次探测的结果，有效期按结果分档（`usage_cache._lifetime`）：
  - 额度与无登录：30 分钟（`CACHE_TTL_SECONDS`）。额度只在账号被使用时变化，换号时又会实时探测，缓存旧一点只影响界面上数字的新旧。
  - 拒绝（`ineligible`、`unsupported_region`，即 `REFUSED_STATUSES`）：24 小时（`REFUSAL_TTL_SECONDS`）。拒绝跟着账号走（所在地区、资格），不随网络变化；改过账号地区或完成验证后用强制刷新立即重新探测。若 `ineligible` 的错误输出包含 Google 账号验证链接，刷新时会提取并保存在 `AccountQuota.message`，经 `inventory` 的 `verify_url` 传给桌面端直接打开验证。
  - 失败：连续失败 1 次后 60 秒（`backoff.RETRY_AFTER_SECONDS`）重试，每多连续失败 1 次间隔翻倍，上限 30 分钟（`backoff.MAX_RETRY_AFTER_SECONDS`）；成功后计数清零。模型清单取不到时用同一条曲线（见 [MODEL_CATALOG_SYSTEM.md](MODEL_CATALOG_SYSTEM.md)）。
  - 强制刷新（`refresh --force`、`refresh --force --email <addr>`、`agyq -f`）对所有档位都无视有效期；单账号刷新通过 `retain_accounts` 保留其余账号的额度与模型缓存。
- 最近一次成功的数据在后续失败时继续展示，并标明已过去多久与失败原因。
- 一次刷新开始后别的进程已探测完的账号不再重复探测。失败的账号会立刻重试一次；但账号不止一个、且没有任何一个得到过 Google 的回答（多半是网络断了）时不重试。

### 判定额度耗尽

- 只看 Stop 事件里 `terminationReason == ERROR` 的：错误文本含「RESOURCE_EXHAUSTED (code 429): Individual quota reached」才是 `QUOTA`；只含 `RESOURCE_EXHAUSTED`、`429` 或 `quota` 的是 `SUSPECT`，只提示、不换号；其余忽略。
- 监管器在 agy 又完成一个回合（`IGNORE`）时，把「额度耗尽」状态恢复为运行中。

### 监管器处理额度耗尽的顺序

1. 处于冷却中（上次放弃后 600 秒内）：只记录，不处理。
2. 会话固定在一个账号上：提示该账号额度用完，不换号。
3. 事件里没有对话 id：无法续接，放弃。
4. 切换后 120 秒（`fast_fail_seconds`）内再次耗尽算一次快速失败，间隔更长则计数清零；连续快速失败达到 `max(1, 轮换账号数 - 1)` 次就放弃，避免把所有账号轮番耗尽。
5. 换号（`_switch`）：持锁并记下原槽位 → 选号 → 写入新账号的登录 → 停掉 agy → 以 `resume_args` 重新启动 → 等待 `credential_grace_seconds`（2 秒）让 agy 读完槽位。
   - 没有可用账号：放弃，保持当前会话，槽位还原。
   - 账号一旦换成新的，槽位就刻意留给新账号：即使续接失败，用户手动运行的 `agy --conversation=…` 也需要一个有额度的账号。

### 选号

- 缓存里已知被拒绝（`refused`）的账号不进入候选：拒绝跟着账号走，实时探测只会让等待换号的会话多等一次。
- 候选先按缓存里最近一次已知的额度排序（只为少探测几次），再逐个实时探测；第一个剩余额度不低于 20%（`MIN_GOOD_PCT`）的立即采用，否则取有额度的里最好的。
- 账号的分数是它在会话模型所属家族的各个桶里最小的剩余百分比；模型家族未知时看全部四个桶。
- 只考虑提供会话模型的账号，见 [MODEL_CATALOG_SYSTEM.md](MODEL_CATALOG_SYSTEM.md)。

### 会话的起始

- `choose_account` 选出起始账号：固定账号就是它本身；自动轮换取参与轮换、提供所选模型的账号里按最近额度最好的。
- `Anchor` 指定 agy 的日志文件；`wait_authenticated` 等日志里出现「OAuth: authenticated successfully as …」，最长 45 秒（`auth_timeout_seconds`），登录的账号与所选不同就取消；确认后 `put_back` 把槽位还给原账号。
- 会话结束或进程被终止时，`finally` 保证 agy 子进程不留下，事件文件被删除。

### 何时监管

- 终端里的 `agy-auto`：只有参与轮换的账号至少两个、是交互式长会话、当前账号不是手动账号时才监管；拿不准的一律直接运行 agy。
- 桌面应用：始终经 `agy-core launch` 监管，会话固定账号或自动轮换由 `--account` 决定。

### 钩子

- `hooks.install` 在 `~/.gemini/config/hooks.json` 的 `agy-auto` 项里登记两个钩子：`Stop`（[agy-auto-hook](../bin/agy-auto-hook)，把事件追加到监管器通过 `AGY_AUTO_EVENTS` 指定的文件）与 `PreInvocation`（[agy-auto-guard](../bin/agy-auto-guard)，在没有监管的会话里一次性提示）。两个脚本都始终回答 `{}`。
- `agy-auto --selftest` 用真实 agy 对假 Cloud Code 服务验证钩子契约是否仍成立；桌面应用在钩子没有就位时给出「一键启用」。

### 状态文件

- `SessionStatus` 在每次变化时原子写入：模式（`pinned` 或 `auto`）、模型、当前账号、状态（`starting`、`running`、`switching`、`exhausted`、`failed`）、对话 id 与给用户看的提示。桌面应用的 Rust 外壳监视该文件并推给窗口。

## 参考

- 测试：[test_supervisor.py](../tests/test_supervisor.py)、[test_supervisor_anchor.py](../tests/test_supervisor_anchor.py)、[test_supervisor_process.py](../tests/test_supervisor_process.py)、[test_selection.py](../tests/test_selection.py)、[test_events.py](../tests/test_events.py)、[test_usage_cache.py](../tests/test_usage_cache.py)、[test_refresh.py](../tests/test_refresh.py)、[test_launch.py](../tests/test_launch.py)、[test_hooks.py](../tests/test_hooks.py)。
- 对真实 agy 的手动验证：[e2e_tui.py](../tests/e2e_tui.py)、[e2e_guard.py](../tests/e2e_guard.py)。
