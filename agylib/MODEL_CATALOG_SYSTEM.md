# 每账号模型清单方案

> 整体架构：[ARCHITECTURE.md](../ARCHITECTURE.md) · 所在模块：[agylib](_ARCH.md) · 相关方案：[ACCOUNT_ROTATION_SYSTEM.md](ACCOUNT_ROTATION_SYSTEM.md)

## 设计目标

- **会话的账号与模型必须互相匹配。** 每个账号能选的模型由它的订阅决定，各不相同（例如只有部分账号提供 Gemini 4 系列）；agy 拒绝在不提供某模型的账号上启动（[launch.py](launch.py) 的 `choose_account`）。所以清单按账号记录，没有全局的一份。
- **所有选号的地方遵守同一条规则**：自动轮换的起始账号、额度用尽后的换号、续接对话、桌面应用里可选的账号与模型。
- **清单未知时不阻断。** 还没读到清单的账号按「不检查」处理，行为与没有清单时一致；界面也不把「还没读到」当成「什么都不提供」。
- **取清单不增加槽位被占用的次数。** 它和额度探测共用同一次钥匙串槽位切换。

## 系统架构

```mermaid
flowchart LR
    agy["agy models"] -->|query_models| learn["refresh: _learn_models"]
    learn --> catalog["ModelCatalog<br/>~/.cache/agy-tools/models.json"]
    catalog --> inventory["inventory.snapshot<br/>available_models"]
    catalog --> need["selection: need_of / Need.capable"]
    need --> launch["launch.choose_account"]
    need --> switch["Supervisor._switch"]
    switch --> resume["argv.resume_args --model"]
    inventory --> rust["Rust commands::accounts"]
    rust --> front["前端 Account.available_models"]
    front --> domain["domain: catalog / modelChoices / quota.autoPick"]
    domain --> ui["NewSessionDialog / ModelField / AccountChoice"]
```

## 核心组件

| 组件 | 位置 | 职责 |
| --- | --- | --- |
| `ModelCatalog` / `Listing` / `Model` | [catalog.py](catalog.py) | 每账号清单、取得时间与失败退避，落盘 |
| `retry_delay` | [backoff.py](backoff.py) | 连续失败后的等待时间，额度探测与清单获取共用 |
| `query_models` | [probe.py](probe.py) | 在槽位登录的账号下运行 `agy models` |
| `_Run._learn_models` | [refresh.py](refresh.py) | 额度探测成功后，在同一次槽位切换里按需取清单 |
| `need_of` / `Need` | [selection.py](selection.py) | 一次选号要满足的模型与家族 |
| `choose_account` | [launch.py](launch.py) | 起始账号的选择与校验 |
| `Supervisor._switch` | [supervisor.py](supervisor.py) | 换号时只考虑提供会话模型的账号 |
| `resume_args` | [argv.py](argv.py) | 续接时显式带上会话的模型 |
| `snapshot` | [inventory.py](inventory.py) | 把已知的清单交给桌面应用 |
| 前端 | [desktop/src/domain](../desktop/src/domain/_ARCH.md) | `catalog`、`modelChoices`、`quota.autoPick` 把同一条规则用于界面 |

## 技术细节

### 取得与节奏

- `agy models` 每行输出 `id<TAB>显示名`，由 `parse_models` 解析；运行超时 30 秒（`MODELS_TIMEOUT_SECONDS`）。
- 只在该账号的额度探测结果为 `ok` 时才取（`_probe_one` → `_learn_models`）：额度探测先落盘，再取清单，清单被中断也不丢额度。
- 清单缓存 24 小时（`CATALOG_TTL_SECONDS`）。取不到清单后按共用的失败退避曲线重试（`backoff.retry_delay`）：连续失败 1 次后 60 秒，每多失败 1 次间隔翻倍，上限 30 分钟；取到清单后计数清零。失败时保留旧清单。取得时间晚于当前时间（时钟被调回）视为需要重取。
- 重试要靠一次完整的额度探测才能顺带取清单，所以退避对槽位占用很关键：一个额度正常、清单却一直取不到的账号，不会在每次刷新时都占用槽位。
- 额度还新鲜、但账号可达且清单缺失或过期时，该账号同样算到期（`_Run.is_due`），下一次刷新会补取清单。
- 强制刷新额度（`refresh --force`）只强制额度，不重取清单；清单是否重取只看上面的时间。清单在额度探测的同一次槽位占用里取，每取一次就让槽位多被占用一次 `agy models` 的时间，所以不随每次刷新重取，清单最长滞后 24 小时。

### 持久化与并发

- 文件 `models.json`：`{"accounts": {邮箱: {"at": 时间, "models": [{"id", "name"}], "failures": 连续失败次数?}}}`（没有失败时省略 `failures`），原子替换；损坏的条目（包括 `failures` 不是非负整数的）逐条丢弃，不丢整份。
- 写入者持有槽位锁，同一时刻只有一个；读后用 `absorb` 合并别的进程新取到的清单（取 `at` 更新的），用 `retain` 去掉已移除的账号。

### 「未知」的含义

- `ModelCatalog.models(email)` 在没有记录或清单为空时返回 `None`。
- `inventory.snapshot` 只在清单已知时输出 `available_models`；前端以字段缺失表示未知。

### 约束的判定

- `need_of(model_id, catalog, listed_on)`：只有 `listed_on` 里某个账号的清单列出该模型 id 时，才把模型作为约束（`Need.model`）。agy 报出的不是清单里的 id，或账号清单未知，都不构成约束，会话保持原先的换号行为。
- `Need.capable(accounts, catalog, exclude)`：过滤出列出该模型的账号；没有约束时是全部。清单未知的账号在有约束时被排除，因为无法证明它提供该模型。
- Stop 事件的 `modelName` 是模型 id（样例见 [tests/fixtures/stop_quota_payload.json](../tests/fixtures/stop_quota_payload.json)）。

### 各个使用点

| 场景 | 规则 |
| --- | --- |
| 固定账号启动 | 清单已知且不含该模型时拒绝启动（`LaunchError`）；清单未知放行 |
| 自动轮换启动 | 候选是参与轮换且提供该模型的账号，没有候选就拒绝启动；其中按家族额度取最好的 |
| 换号 | 以额度耗尽的账号的清单判定模型是否构成约束；候选是 `need.capable(pool, catalog, exclude=耗尽账号)`；没有候选时提示「没有其它账号支持…」，保持当前会话 |
| 续接 | `resume_args(..., model=need.model_id)` 显式传 `--model`：目标账号的默认模型可能不同 |
| 桌面应用 | `startCandidates` 给出候选账号（自动轮换时是参与轮换的账号）；`modelChoices` 按家族分组并统计每个模型有几个账号提供；`canStartOn` 与 `autoPick(…, modelId)` 与核心的规则一致 |

### 界面如何呈现

- 模型下拉只列候选账号提供的模型；自动轮换时只有部分账号提供的模型标注「仅 N 个账号」，只剩一个账号提供时说明它额度用完后无法自动换号。
- 换了账号而原来的模型不再可用，回退到默认模型并说明原因；清单未知时只提供默认模型并说明。
- 不支持会话模型的账号在账号选择里不可选，并说明原因；续接对话时模型固定，只列能运行它的账号。
- Gemini 4 的标记由 `available_models` 的模型 id 判定，清单未知时不显示。

## 参考

- 测试：[test_catalog.py](../tests/test_catalog.py)、[test_refresh_models.py](../tests/test_refresh_models.py)、[test_selection.py](../tests/test_selection.py)、[test_launch.py](../tests/test_launch.py)、[test_supervisor_models.py](../tests/test_supervisor_models.py)；前端 `desktop/src/domain/*.test.ts` 与 `NewSessionDialog*.test.tsx`。
- 夹具：[agy_models_standard.txt](../tests/fixtures/agy_models_standard.txt)、[agy_models_gemini4.txt](../tests/fixtures/agy_models_gemini4.txt)。
