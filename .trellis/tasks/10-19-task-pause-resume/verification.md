# Verification evidence

## Baseline before pause implementation

- Runtime: outer `.venv/Scripts/python.exe`, Python 3.14.6, with numpy and pyautogui available.
- Command from inner repository: `../.venv/Scripts/python.exe -X utf8 -m unittest discover -s tests`.
- Result: 236 tests in 27.356 seconds, 4 failures and 1 error. Full local output: `baseline-tests.log`.
- Existing failures in `test_duelist_road.DuelistRoadDuelTest`: `test_after_duel_fails_after_bounded_wait`, `test_after_duel_stops_on_activity_page_without_clicking_back`, `test_prepare_clicks_start_once_and_waits_for_duel_button`, `test_prepare_fails_when_roulette_never_produces_duel_button`.
- Existing error: `test_duelist_road.DuelistRoadGUITest.test_run_duel_dispatches_duelist_road_worker` constructs a config SimpleNamespace without `save`.
- System Python lacks numpy; its separate baseline run also had a selected-copy color-gate import error and skipped 19 dependency-bound tests. Use the outer virtual environment for final validation.

## 2026-10-20 控件与传送门返回次数增量验证

- 已合并为一个开始/暂停/继续按钮。停止后立即显示禁用的“开始”，线程退出后启用；正常和异常结束同样恢复“开始”。
- 返回间隔为正整数，默认 1；N=3 的前 7 轮依次为留、留、返、留、留、返、留。关闭返回时次数输入禁用，未完成的编辑不参与校验，保留上次有效配置。
- 实现阶段相关回归共 119 项通过：portal 37、GUI pause 14、config 6、task control 12、base popup 18、post duel results 11、passer alert 21。6 个改动 Python 文件编译通过，改动范围 whitespace 检查通过。
- `ui_controls_smoke.py` 对真实 Tk 按钮执行 invoke，通过一次启动、暂停进度冻结、继续不重启、暂停中停止、正常完成、异常退出及勾选启用次数输入、保存/重载和无效输入检查。结果保存在 `ui-controls-smoke.json`。
- 模拟任务使用临时配置，启动准备和通知均被 mock；没有游戏内操作或真实飞书发送。旧配置文件及其凭据未改动。
- 独立复核未发现本次生产代码缺陷；清理了卡片转换、决斗者之路测试夹具中废弃的 pause_button 引用，新增“结算中保存配置不改变本轮策略、下一轮重新计算”的回归。
- 最终相关回归 120/120 通过；全量回归共 321 项，317 通过、4 项历史 DuelistRoad 失败、0 errors；失败名称与下方基线一致。日志：`controls-review-focused-tests.log`、`controls-review-full-tests.log`。
- 8 个 Python 文件编译及改动范围 git diff --check 通过。未发现项目 lint/type 配置，环境未安装 ruff/mypy/pyflakes/pyright，因此不宣称这些检查通过。全仓 whitespace 检查有既存 config/config.txt 文件末尾空行，未改动此配置。
- 下方内容为 2026-10-19 原始暂停实现的历史验证记录。

## Implementation verification

- Implementer ran full discovery with the project virtual environment: 258 tests in 19.248 seconds, 4 failures and 0 errors. All four failures are the exact pre-existing DuelistRoad behavior assertions listed above. The pre-existing GUI fixture error was resolved by updating its config/save and shared-worker dispatch mocks to current behavior, without changing that task's production logic.
- New controller/GUI/input/race suites: 22 tests passed. Card conversion suite: 51 tests passed. Compileall passed.
- Final implementation output: `implementation-tests.log`.

## Independent final review

- Fixed one missed checkpoint at the top of `EventDispatcherService.dispatchEvent` so an unrecognized event branch still honors pause and paused-stop.
- Bounded stdout buffering to 10000 nonblocking entries with an overflow summary and 1000 entries per Tk callback, preventing log producers from blocking the worker or monopolizing Tk.
- Added three behavioral regressions for event-loop pause/stop, bounded draining/rescheduling and nonblocking queue overflow. Controller + GUI suites: 25/25 pass.
- Full final regression: 261 tests in 18.462 seconds, 257 pass, exactly the same four pre-existing DuelistRoad failures, no errors. Evidence: `reviewer-tests.log`.
- Compileall and relevant diff whitespace checks passed. No configured lint/type checker or installed ruff/mypy/pyflakes/pyright; those checks are not claimed.
- Verified controller/round lock ordering, atomic timeout claim before notification, notification outside controller locks, and old monitor cancellation before restart. No remaining task-specific findings.

## UI verification

- Used `ui_smoke.py`: real YugiohGUI/Tk controls, a task-local temporary configuration, mocked startup preparation and notifications, and a simulated worker using the actual task controller. No game input or real webhook calls.
- Controlled the visible window using `@oai/sky` through node_repl, after selecting its unique returned window. Inspected the new four-button row; all controls fit without clipping.
- Started once: progress advanced; pause changed the label to “继续”. Progress remained exactly 39 for 20.97 seconds while the worker stayed alive.
- Clicked continue: label returned to “暂停”, progress advanced beyond 39 and run count stayed 1 (no restart).
- Paused again at progress 113, then clicked stop: worker exited; start re-enabled and pause returned to disabled “暂停”.
- Restarted: run count became 2 and progress advanced immediately with normal “暂停” state. Stopped and closed the smoke window cleanly.
- State transition evidence: `ui-verified.json` and `ui-paused-before.json`. The harness required desktop-visible execution outside the restricted shell desktop; no Windows settings were changed.
- This verifies real GUI behavior with a simulated task. No live-game automation was performed.
