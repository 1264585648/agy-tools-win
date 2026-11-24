# tests — Python 测试

> 整体架构：[ARCHITECTURE.md](../ARCHITECTURE.md) · 上级模块：[agy-tools 仓库根](../_ARCH.md)

## 架构概述

unittest 测试：agylib 的单元与进程级测试、对脚本化假 agy 的监管器测试、对真实输出的夹具测试。
tests/__init__.py 让所有测试碰不到真实 agy；e2e_*.py 是需要真实 agy 的手动脚本，不在自动测试里。

## 文件清单

| 文件 | 地位 | 职责 | I/O/P |
| --- | --- | --- | --- |
| `__init__.py` | 辅助 | 测试包：把 probe.AGY_BIN 指向不存在的路径，保证没有测试会碰到真实 agy。 | — |
| `core_command.py` | 辅助 | agy-core 命令测试共用的临时环境。 | — |
| `e2e_guard.py` | 手动 | 对真实 agy 检查 guard 钩子的端到端脚本，手动运行：python -m tests.e2e_guard。 | — |
| `e2e_tui.py` | 手动 | 对真实 agy 的 TUI 检查 agy-auto 的端到端脚本，手动运行：python -m tests.e2e_tui。 | — |
| `fake_agy.py` | 辅助 | 监管器测试用的脚本化假 agy。 | — |
| `fake_usage_agy.py` | 辅助 | 额度与模型清单探测用的假 agy，由 FAKE_USAGE_MODE 控制行为。 | — |
| `fixtures/agy_models_gemini4.txt` | 资源 | agy models 的输出：提供 Gemini 4 系列的账号。 | — |
| `fixtures/agy_models_standard.txt` | 资源 | agy models 的输出：不含 Gemini 4 系列的账号。 | — |
| `fixtures/matrix_quotas.json` | 资源 | 全账号额度矩阵渲染的输入。 | — |
| `fixtures/stop_quota_payload.json` | 资源 | 额度耗尽时 agy 交给 Stop 钩子的载荷样例。 | — |
| `fixtures/usage.json` | 资源 | 单账号额度渲染的输入（agy /usage 输出的形状）。 | — |
| `fixtures/usage_gemini4.json` | 资源 | agy /usage 的输出：提供 Gemini 4 的账号。 | — |
| `fixtures/usage_real.json` | 资源 | 真实账号的 agy /usage 输出。 | — |
| `golden/matrix_color.bin` | 资源 | 全账号矩阵视图的彩色渲染期望。 | — |
| `golden/matrix_plain.bin` | 资源 | 全账号矩阵视图的无色渲染期望。 | — |
| `golden/single_color.bin` | 资源 | 单账号视图的彩色渲染期望。 | — |
| `golden/single_plain.bin` | 资源 | 单账号视图的无色渲染期望。 | — |
| `golden/stale_color.bin` | 资源 | 矩阵视图里显示旧数据与失败账号时的彩色渲染期望。 | — |
| `golden/stale_plain.bin` | 资源 | 矩阵视图里显示旧数据与失败账号时的无色渲染期望。 | — |
| `mcp_stub.py` | 辅助 | 最小的 MCP stdio 服务，用来检查 agy 退出时如何对待它的服务。 | — |
| `probe_results.py` | 辅助 | 额度与清单测试里 agy 探测各种结束方式的样例。 | — |
| `refresh_child.py` | 辅助 | 终止测试的子进程：首次探测永不结束的刷新。 | — |
| `refresh_harness.py` | 辅助 | refresh_stale 测试共用的准备：脚本化的 agy 回答、一个钥匙串、临时缓存。 | — |
| `scenario.py` | 辅助 | 监管器测试的脚手架：脚本化的假 agy 与脚本化的选号器。 | — |
| `supervisor_harness.py` | 辅助 | 信号测试的进程入口：监管假 agy 直到它结束。 | — |
| `support.py` | 辅助 | 各测试共用的替身与工具：假钥匙串、文件钥匙串、令牌构造、监管器构造与进程存活检查。 | — |
| `test_accounts.py` | 测试 | 槽位与账号仓库：邮箱与登录解析、账号列表、轮换名单、槽位锁、钥匙串拒绝与校验。 | — |
| `test_add_account.py` | 测试 | 对一个在空槽位打印登录提示的假 agy 添加账号。 | — |
| `test_argv.py` | 测试 | 哪些调用由监管器接管，以及续接参数。 | — |
| `test_backoff.py` | 测试 | 失败退避曲线：首次等待、逐次翻倍、上限，以及异常的次数。 | — |
| `test_catalog.py` | 测试 | 模型清单：解析 agy models，记住每个账号提供的模型，以及取不到清单后的退避与落盘。 | — |
| `test_cli_accounts.py` | 测试 | agy-core accounts：应用能得知的每个账号信息。 | — |
| `test_cli_auto.py` | 测试 | agy-auto 入口：何时监管、何时让开，以及钩子命令。 | — |
| `test_cli_core.py` | 测试 | agy-core 各命令，在临时环境与假钥匙串里进程内运行。 | — |
| `test_cli_quota.py` | 测试 | agyq 的接线：何时刷新、打印什么、如何结束。 | — |
| `test_cloud_relay.py` | 测试 | Cloud Code 旁路采集与会员类型、地区码、模型标签和默认模型的缓存与快照流转。 | — |
| `test_conversation_meta.py` | 测试 | 从 agy 日志与只读摘要库追踪对话 id、标题与执行状态。 | — |
| `test_entrypoint.py` | 测试 | 桌面应用运行的 bin/agy-core 脚本，以及应用如何打包它。 | — |
| `test_events.py` | 测试 | Stop 事件的解析、分类与增量读取。 | — |
| `test_fakecloud.py` | 测试 | 假 Cloud Code 服务：模型调用得到额度错误，其余请求被转发。 | — |
| `test_guard.py` | 测试 | guard 钩子：提示谁、提示几次，以及它绝不拖住 agy。 | — |
| `test_hooks.py` | 测试 | 钩子配置的安装、移除与检查，以及两个钩子脚本。 | — |
| `test_journal.py` | 测试 | 日志与桌面通知：尽力而为，绝不打断会话。 | — |
| `test_keychain_real.py` | 测试 | 在一次性钥匙串文件上用真实 security 工具验证 MacKeychain。 | — |
| `test_launch.py` | 测试 | 会话启动：选账号、确认登录、归还槽位。 | — |
| `test_package.py` | 测试 | 过旧的解释器导入包时会说明原因。 | — |
| `test_probe.py` | 测试 | query_usage 与 query_models 对脚本化的假 agy。 | — |
| `test_proctree.py` | 测试 | 进程树快照与回收，使用真实进程。 | — |
| `test_quota.py` | 测试 | 额度报告的解析与额度的 JSON 形状。 | — |
| `test_quota_from_result.py` | 测试 | agy /usage 的结束方式如何决定账号状态。 | — |
| `test_refresh.py` | 测试 | refresh_stale：探测哪些账号、重试、落盘与槽位安全。 | — |
| `test_refresh_models.py` | 测试 | 刷新与模型清单：何时取清单，以及失败可以动到什么。 | — |
| `test_refresh_process.py` | 测试 | 刷新在探测中途被终止时，槽位必须原样留下。 | — |
| `test_render.py` | 测试 | 终端渲染，逐字节对照 golden 文件。 | — |
| `test_roster.py` | 测试 | 账号列表与轮换名单的编辑。 | — |
| `test_selection.py` | 测试 | 换号选择：家族、所需模型、打分、排序与选出账号。 | — |
| `test_selftest.py` | 测试 | agy-auto --selftest 的结论、沙箱准备与验证标记。 | — |
| `test_status.py` | 测试 | agy-auto --status：在进程表里区分受监管与普通 agy 会话。 | — |
| `test_supervisor.py` | 测试 | 监管器的决定：切换、放弃、止损与警报。 | — |
| `test_supervisor_anchor.py` | 测试 | 锚定账号的会话：确认的启动、固定账号的额度处理与实时名单。 | — |
| `test_supervisor_models.py` | 测试 | 按账号模型清单切换：会话只会换到提供其模型的账号。 | — |
| `test_supervisor_process.py` | 测试 | 监管器的进程处理：加锁、竞争、终止、续接失败与真实信号。 | — |
| `test_usage_cache.py` | 测试 | 额度缓存：推进、是否需要探测、展示视图与落盘。 | — |
| `test_user_copy.py` | 测试 | 核心可能展示给用户的文案，全部是写给用户看的措辞。 | — |
| `tmpdir.py` | 辅助 | 给每个测试一个独立临时目录的 TestCase 基类。 | — |
| `tui_harness.py` | 辅助 | TUI 端到端运行的进程入口：监管器在伪终端里驱动真实 agy。 | — |

## 模块依赖

- 依赖：[`agylib`](../agylib/_ARCH.md)
- 被依赖：无
- 其他：测试还会读取 `bin/agy-core`（入口脚本）与 `desktop/src-tauri/tauri.conf.json`（打包配置）。
