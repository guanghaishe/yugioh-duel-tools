# Task Pause, Resume and Cancellation

## 1. Scope / Trigger

Apply when adding a GUI task, automation input, retry wait, or per-round watchdog. All eleven GUI entry points share the same worker-scoped controller; standalone scripts retain ordinary behavior when no controller is bound.

## 2. Signatures

Defined in `yugioh_auto_duel/util/TaskControl.py`:

```python
TaskControl(stop_event=None, *, clock=time.monotonic)
TaskControl.pause() -> bool
TaskControl.resume() -> bool
TaskControl.stop()
TaskControl.finish()
TaskControl.checkpoint() -> int
TaskControl.active_time() -> float
TaskControl.wait(seconds, event=None) -> bool
task_scope(control)  # context manager, bound only on the calling thread
checkpoint() -> int
sleep(seconds)
wait_event(event, seconds) -> bool
watchdog(seconds, callback, args=(), *, claim_callback=False)
```

`TaskCancelled` derives from `BaseException` and remains importable through `gui.YugiohGUI`. `YugiohGUI.toggle_pause()` controls the current `task_control` and merged `start_button`.

## 3. Contracts

- Create a fresh controller for each GUI launch and bind it with `task_scope` in `_run_worker`; release the scope and finish the controller on every exit.
- `pause`/`resume` return false for duplicate transitions, finished tasks, or tasks already stopping. Stop takes precedence over pause and wakes waiting workers. Never forcibly suspend a Windows thread.
- Use `sleep` for all GUI-reachable waits and `wait_event` for event waits. Effective monotonic running time excludes all paused intervals; both sleep and watchdog budgets freeze during pause. Never mutate the global standard `time.sleep` function.
- Call `checkpoint` before automation input and at loop boundaries that can otherwise run without waiting. An already submitted OS input or capture completes before the next checkpoint; the game itself continues running.
- Image-based click helpers compare checkpoint generations around detection and repeat detection when a pause crossed it. Recovery from arbitrary manual game-state changes is outside this contract.
- `watchdog` selects ActiveTimer when a controller is bound, otherwise ordinary `threading.Timer`. GUI watchdogs pass `claim_callback=True`; their callback accepts `_claim_only=True`, atomically checks round completion, marks timeout, requests stop, and returns a notification closure. The closure runs outside the controller condition lock so network delivery cannot freeze Tk.
- Lock ordering is controller condition, then round state lock. Round completion releases its state lock before calling timer.cancel; never cancel while holding the round lock.
- Only the Tk main thread changes widgets. Thread completion polling carries the original thread identity; stale callbacks cannot clear a newer task. Worker stdout uses a bounded queue (10000 entries), nonblocking writes with an overflow summary, and at most 1000 entries per Tk drain so noisy loops cannot monopolize the event loop or grow an unbounded queue.
- One `start_button` handles start, pause and resume. Idle: enabled “开始”. Running: enabled “暂停”. Paused: enabled “继续”. Stopping: disabled “开始” until the current worker exits; natural and exceptional completion also restore enabled “开始”. Do not render a separate pause widget. Stopping a paused task never requires resume.
- No pause state is saved to configuration; a subsequent task starts running.

## 4. Validation & Error Matrix

| Condition | Required behavior |
| --- | --- |
| Worker paused during sleep or card event wait | No next input; remaining active wait budget retained |
| Stop or timeout while paused | Stop wins, wait unwinds with TaskCancelled |
| Finished task receives late pause/resume | Return false; no restarted worker |
| Expiry and pause compete | Shared condition serializes their claims; no stale expiry after successful pause |
| Round completed before expiry claim | No stop or alert; cancelled monitor exits |
| Alert delivery blocks or fails | Controller already stopped; GUI control lock not held during delivery |
| No task scope on another thread | Normal standard sleep/Event behavior |
| Negative sleep duration | ValueError |

## 5. Good / Base / Bad Cases

- Good: pause during an in-round wait, resume with the same progress, then stop while paused; widgets return to idle through main-thread polling.
- Base: an unbound standalone utility calls sleep and uses standard time.sleep.
- Bad: polling pause only between rounds lets an in-round click loop continue. A wall-clock Timer also expires during a deliberate pause unless it uses the active-time controller.

## 6. Tests Required

- Controller tests: progress frozen/resumed once, repeated toggles without double-counting, sleep/event budgets, paused-stop wakeup, scope isolation, finished task and fresh task, timer cancel/stop suppression.
- GUI tests: all eleven entries share the worker scope; button transitions; preparation paused before worker starts; exception/cancel cleanup; old completion callback cannot change new state; stdout updates only on the Tk thread, returns after a bounded drain, and stays nonblocking on overflow.
- Event dispatcher loops must checkpoint even when an unknown event filename matches no branch; test that pause blocks the loop and resume or paused-stop releases it correctly.
- Input tests: no click/scroll during pause; image-based detection repeats after a pause crossing capture; card conversion event waits use the same controller.
- Watchdog tests: default 2700/900/300 second thresholds, configured passer first/later minutes converted to seconds with matching log/alert messages, pause budget exclusion, atomic timeout claim, notification outside the condition lock, completed/cancelled monitor silence, no extra round after timeout. Passer minute keys and load/save behavior are defined in [Error Handling](./error-handling.md).
- Use controlled clocks and Events instead of long waits. Verify real Tk controls with a simulated worker before claiming UI validation; disclose separately whether live-game verification happened.

## 7. Wrong vs Correct

```python
# Wrong: changes sleep behavior on every thread and cannot freeze card Event.wait.
time.sleep = interruptible_sleep
```

```python
from util.TaskControl import checkpoint, sleep, task_scope

with task_scope(control):
    checkpoint()
    perform_one_step()
    sleep(1)  # only the bound worker pauses; stop still wakes it
```
