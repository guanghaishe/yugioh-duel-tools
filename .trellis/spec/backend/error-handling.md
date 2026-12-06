# Error Handling

> How errors are handled in this project.

---

## Overview

<!--
Document your project's error handling conventions here.

Questions to answer:
- What error types do you define?
- How are errors propagated?
- How are errors logged?
- How are errors returned to clients?
-->

(To be filled by the team)

---

## Error Types

<!-- Custom error classes/types -->

(To be filled by the team)

---

## Error Handling Patterns

<!-- Try-catch patterns, error propagation -->

(To be filled by the team)

---

## API Error Responses

<!-- Standard error response format -->

(To be filled by the team)

---

## Common Mistakes

<!-- Error handling mistakes your team has made -->

(To be filled by the team)

## Scenario: Best-effort Feishu automation alerts

### 1. Scope / Trigger

- Apply this contract whenever an unattended automation task reports an anomaly through a Feishu group custom-bot Webhook.
- Alert delivery is secondary to local task safety: a notification failure must never hide the anomaly, block cooperative cancellation, or raise into the automation worker.

### 2. Signatures

```python
Config.yugioh_auto_duel_feishu_webhook_url: str

def send_feishu_alert(
    message: str,
    webhook_url: str,
    timeout: int = 5,
) -> bool: ...
```

### 3. Contracts

- Configuration key: `[Settings].yugioh_auto_duel_feishu_webhook_url` in `config/config.txt`.
- The Webhook URL is a credential. It may be passed to the notifier but must never appear in logs, exceptions surfaced to users, or test output.
- Outgoing payload:

```json
{
  "msg_type": "text",
  "content": {"text": "<at user_id=\"all\">所有人</at>\n游戏王自动决斗告警\n<details>"}
}
```

- Every alert starts with exactly one `<at user_id="all">所有人</at>` marker, followed by the stable `游戏王自动决斗告警` keyword used by the bot's security rule.
- Return `True` only when the response is a JSON object whose `code` or legacy `StatusCode` equals integer `0`; otherwise return `False`.
- Callers continue their local failure/stop path regardless of the returned value.

### 4. Validation & Error Matrix

| Condition | Required behavior |
|---|---|
| URL is empty or not a string | Do not send; log a redacted configuration error; return `False` |
| URL cannot construct an HTTP request | Log only the exception type; return `False` |
| Timeout, URL error, OS error, or incomplete HTTP response | Log only the exception type; return `False` |
| Response cannot be decoded as UTF-8 JSON | Log a response-format error; return `False` |
| Response JSON is not an object | Log a response-shape error; return `False` |
| Feishu returns a non-zero code | Log the service rejection without the Webhook; return `False` |
| Feishu returns `code: 0` or `StatusCode: 0` | Log success; return `True` |

### 5. Good / Base / Bad Cases

- Good: a valid Webhook accepts the alert and the notifier returns `True`.
- Base: the Webhook is blank in a development configuration; the notifier returns `False` without making a request.
- Bad: the URL is malformed, the network times out, or the response is truncated; the notifier catches the boundary error and returns `False` while the automation still records/stops the failed task.

### 6. Tests Required

- Success response: assert the exact text prefix, exactly one all-members mention, payload shape, configured timeout, and `True` result.
- Missing or non-string URL: assert no HTTP call and `False` result.
- Malformed URL, network failure, and incomplete response: assert `False`, no uncaught exception, and no Webhook value in captured output.
- Non-object JSON and non-zero Feishu response: assert `False`.
- Legacy `StatusCode: 0`: assert backward-compatible success.
- Business callers: mock `send_feishu_alert` and assert anomaly counters or stop events are updated before/independently of delivery.

### 7. Wrong vs Correct

#### Wrong

```python
# Leaks the credential and lets network failures escape into the worker.
print(f"Sending alert to {webhook_url}")
urllib.request.urlopen(webhook_url)
```

#### Correct

```python
sent = send_feishu_alert(message, webhook_url, timeout=5)
if not sent:
    print("飞书告警发送失败，已保留本地异常处理结果")
```

The caller does not retry indefinitely and does not change its local anomaly decision based on `sent`.

### HOME / WORLD page failures at the GUI worker boundary

- `YugiohGUI._run_worker(target_func, func_name, duel_times, control=None)` handles
  `MapPageError` from both `BaseDuel.prepare_task()` and the worker body.
- Set `stop_flag = True`, stop the bound TaskControl (which sets stop_event and
  wakes paused waits), and log the failure before
  attempting delivery through `send_feishu_alert`. Send once per failed worker,
  using the configured Webhook and including the task name, HOME / WORLD page
  failure description, original exception reason, and occurrence time.
- Keep notification at this boundary rather than individual map checks so a
  propagated exception does not trigger duplicate notifications. Portal resource
  exhaustion stops at the portal worker boundary and sends its own terminal
  notification; it never starts passer cleanup.
- Delivery returning `False` must not undo cancellation. `TaskCancelled` and
  normal completion do not send a page-failure alert; `AppearancePopupError`
  retains its existing handling.
- Regression tests must cover startup failure (worker never called), runtime
  HOME and WORLD failures (no next cleanup round, watchdog cancelled), delivery
  returning `False`, unchanged standard `time.sleep`, and normal/manual-stop paths.
  Use the scoped waits and lifecycle contract in [Task Control](./task-control.md).

### Portal failures at the GUI worker boundary

- Portal startup, construction, popup, capture/input and other execution
  exceptions must stop the controller before sending one Feishu alert at
  `_run_worker`. Include task type, exception type, reason and occurrence time.
- After each portal duel, check `duel_success_flag` before logging completion
  or starting another round. False without resource exhaustion is a terminal
  failure, even when the lifecycle returned without raising.
- Preserve the dedicated resource-exhaustion and watchdog alerts. Exceptions
  unwinding an already requested stop must not send a second terminal alert.
  Normal completion and manual cancellation stay quiet. Delivery returning
  False must not undo the stop. A killed process or power loss requires an
  external monitor and cannot be covered by an in-process notifier.
- Regression: startup/runtime exceptions including AppearancePopupError and
  MapPageError, constructor failure, silent false result, timeout followed by
  an ordinary exception, normal completion and manual cancellation.

## Scenario: UTF-8 configuration round trips on Windows

### 1. Scope / Trigger

- Apply whenever `Config` reads or rewrites `config/config.txt`.
- The file may contain Chinese comments or values. Windows locale defaults such as GBK are not a valid implicit storage contract.

### 2. Signatures

```python
config.read(config_file_path, encoding="utf-8")

with open(config_file_path, "w", encoding="utf-8") as config_file:
    config.write(config_file)
```

### 3. Contracts

- `config/config.txt` is UTF-8 for both reads and writes.
- Every read path, including the read-before-write path in `Config.save()`, must pass `encoding="utf-8"` explicitly.
- Comments and string values may contain Chinese text and must survive a read, save, and reload cycle.

### 4. Validation & Error Matrix

| Condition | Required behavior |
|---|---|
| UTF-8 file with ASCII-only values | Load and save normally |
| UTF-8 file with Chinese comments | Load without `UnicodeDecodeError` |
| UTF-8 file with Chinese string values | Preserve the value across save and reload |
| Read path omits `encoding` on Chinese Windows | Forbidden: it can decode with GBK and fail on valid UTF-8 bytes |

### 5. Good / Base / Bad Cases

- Good: a UTF-8 configuration with Chinese comments and values round-trips unchanged.
- Base: an empty or newly created configuration is written as UTF-8 and reloads successfully.
- Bad: writing with UTF-8 but calling `ConfigParser.read(path)` without an encoding makes behavior depend on the machine locale.

### 6. Tests Required

- Create a temporary UTF-8 configuration containing a Chinese comment and Chinese string value.
- Assert `Config` loads the value.
- Call `Config.save()`, read the file back as UTF-8, and assert the value remains.
- Construct a second `Config` from the saved file and assert the value again.

### 7. Wrong vs Correct

#### Wrong

```python
config.read(self.config_file_path)  # Uses the platform default encoding.
```

#### Correct

```python
config.read(self.config_file_path, encoding="utf-8")
```

All readers and writers must use the same explicit encoding.

## 场景：后台任务看门狗的完成/超时竞态

### 1. 适用范围

- 对一次后台任务设置 `TaskControl.watchdog` 超时告警时，适用本约定；有绑定控制器时使用有效运行时间监控，无绑定控制器时兼容 `threading.Timer`。
- 每轮任务必须创建独立的完成状态、超时状态、锁和定时器，不能跨轮复用。

### 2. 执行约定

- 启动任务前启动定时器；任务正常返回或异常退出时，都必须在 `finally` 中取消定时器。
- Standalone passer cleanup reads `[Settings].passer_duel_first_run_timeout_minutes` for round 1 (default 45) and `passer_duel_subsequent_run_timeout_minutes` for later rounds (default 15) from UTF-8 `config/config.txt`. Both are positive integers in minutes; missing, blank, non-integer or non-positive values independently retain their defaults. Restart the application after manual edits. `Config.save()` persists both loaded values when saving UI settings. Convert minutes to seconds once when creating each watchdog and pass that same threshold to the timeout callback, log and alert. Since 2026-10-27, insufficient portal items stop the whole task and notify Feishu without fallback cleanup.
- 传送门决斗每轮超时阈值保持 300 秒（5 分钟）。
- 暂停期间不消耗超时预算；恢复后按剩余预算继续。暂停和超时认领必须在控制器条件锁下串行判定。
- GUI 超时回调使用 `_claim_only=True` 在锁内认领本轮超时并停止控制器，返回通知闭包；锁外执行通知，禁止持有控制器锁发送网络请求。锁顺序及完整接口见 [Task Control](./task-control.md)。
- 任务完成路径与超时回调必须使用同一把锁，分别写入完成状态和超时状态。
- 超时回调在锁内检查：任务已经完成或本轮已经超时则立即返回；否则只把本轮标记为超时一次。
- 超时标记完成后，先设置本地停止标志和停止事件，再执行飞书告警。通知失败不得阻断停止流程。
- 工作线程从任务调用返回后必须检查本轮超时状态；已经超时则退出循环，不能进入下一轮。
- 告警至少包含任务类型、超时阈值和发生时间。

### 3. 禁止写法

```python
# 错误：检查和写入没有互斥，任务刚返回时可能产生误告警。
if not completed_event.is_set():
    timeout_event.set()
```

### 4. 正确写法

```python
with state_lock:
    if completed_event.is_set() or timeout_event.is_set():
        return
    timeout_event.set()

# 任务结束路径使用同一把锁。
with state_lock:
    completed_event.set()
watchdog.cancel()
```

### 5. 必需测试

- 正常返回：定时器启动并取消，不发送告警。
- 异常退出：`finally` 仍取消定时器。
- Assert default passer thresholds of 2700/900 seconds and 45/15 minute messages explicitly. Also test custom first/later minute values driving the watchdog, stop, log and alert; legacy/invalid config fallback; and preservation through UI save/reload.
- 传送门物品不足时断言不启动路人清理、当前监控已取消、先停止再通知且通知失败不影响结束；见 [Portal Return Interval](./portal-return-interval.md)。
- 超时回调重复执行：只发送一次告警，并设置停止标志与停止事件。
- 已完成任务的延迟回调：不得告警。
- 暂停时冻结预算；到期先认领时后来的暂停不能成功；暂停先成功时不能误报。通知等待期间 GUI 控制器仍可响应。
- 超时任务返回后：不得继续下一轮。

## 场景：连续异常的单周期有界告警

### 1. 适用范围

- 同一种异常连续出现时，需要在当前异常周期内持续提醒，但又必须限制消息总量时，适用本约定。
- “连续异常轮数”和“本周期已发告警次数”是两个独立状态，不能只通过当前轮数临时推算并代替持久状态。

### 2. 路人清理告警契约

- `PASSER_NO_OUTPUT_ALERT_THRESHOLD = 6`：连续第 1 至第 5 轮无产出保持静默，第 6 轮首次告警。
- `PASSER_NO_OUTPUT_ALERT_LIMIT = 15`：第 6 至第 20 轮每轮告警，本周期最多发送 15 次；第 21 轮及以后不再发送。
- 每一轮仍需递增连续无产出轮数，即使本周期已达到告警上限。
- 任一路人数或钥匙数大于 0 时，必须同时把连续无产出轮数和本周期已发告警次数重置为 0。
- 新周期再次达到第 6 轮时，告警序号必须重新从第 1 次开始。
- 告警正文必须包含当前连续轮数、6 轮阈值、本周期告警序号及 15 次上限。

### 3. 必需测试

- 显式断言常量为 6 和 15，避免测试与错误常量使用同一公式而同时通过。
- 第 5 轮不告警，第 6 轮发送第 1 次告警。
- 第 20 轮发送第 15 次告警，第 21 轮不新增告警。
- 路人产出和钥匙产出都要分别验证两项状态同时重置。
- 恢复产出后的新周期需要重新连续 6 轮，并从第 1 次告警开始。
