import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from util.TaskControl import (
    ActiveTimer, TaskCancelled, TaskControl, checkpoint, current_control,
    sleep, task_scope, wait_event, watchdog,
)


class TaskControlTest(unittest.TestCase):
    def launch(self, control, action):
        started, finished = threading.Event(), threading.Event()
        errors = []

        def run():
            try:
                with task_scope(control):
                    started.set()
                    action()
            except BaseException as exc:
                errors.append(exc)
            finally:
                finished.set()

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        self.addCleanup(control.stop)
        self.addCleanup(lambda: (control.stop(), thread.join(1)))
        self.assertTrue(started.wait(1))
        return thread, finished, errors

    def test_paused_worker_keeps_progress_and_resumes_once(self):
        control = TaskControl()
        actions = ["first"]
        control.pause()
        _, done, errors = self.launch(control, lambda: (checkpoint(), actions.append("second")))
        self.assertFalse(done.wait(0.05))
        self.assertEqual(actions, ["first"])
        self.assertTrue(control.resume())
        self.assertTrue(done.wait(1))
        self.assertEqual(actions, ["first", "second"])
        self.assertEqual(errors, [])

    def test_stop_while_paused_unwinds_and_cannot_resume(self):
        control = TaskControl()
        control.pause()
        _, done, errors = self.launch(control, checkpoint)
        control.stop()
        self.assertTrue(done.wait(1))
        self.assertIsInstance(errors[0], TaskCancelled)
        self.assertFalse(control.resume())
        self.assertFalse(control.pause())
        self.assertFalse(issubclass(TaskCancelled, Exception))

    def test_repeated_toggles_freeze_clock_without_double_counting(self):
        now = [10.0]
        control = TaskControl(clock=lambda: now[0])
        for i in range(5):
            self.assertTrue(control.pause())
            self.assertFalse(control.pause())
            now[0] += 100
            self.assertEqual(control.active_time(), 10 + i)
            self.assertTrue(control.resume())
            self.assertFalse(control.resume())
            now[0] += 1
        self.assertEqual(control.active_time(), 15)
        self.assertEqual(control.generation, 5)

    def test_sleep_preserves_remaining_active_budget(self):
        now = [0.0]
        control = TaskControl(clock=lambda: now[0])
        entered = threading.Event()
        original_wait = control._condition.wait

        def waiting(timeout):
            entered.set()
            return original_wait(timeout)

        with mock.patch.object(control._condition, "wait", side_effect=waiting):
            _, done, errors = self.launch(control, lambda: sleep(10))
            self.assertTrue(entered.wait(1))
            with control._condition:
                now[0] = 4
                control.pause()
                now[0] = 104
                control._condition.notify_all()
            self.assertFalse(done.wait(0.05))
            control.resume()
            with control._condition:
                now[0] = 109
                control._condition.notify_all()
            self.assertFalse(done.wait(0.05))
            with control._condition:
                now[0] = 110
                control._condition.notify_all()
            self.assertTrue(done.wait(1))
        self.assertEqual(errors, [])

    def test_external_event_wait_pauses_and_stop_wakes(self):
        control = TaskControl()
        control.pause()
        _, done, errors = self.launch(control, lambda: wait_event(threading.Event(), 0.01))
        self.assertFalse(done.wait(0.05))
        control.stop()
        self.assertTrue(done.wait(1))
        self.assertIsInstance(errors[0], TaskCancelled)

    def test_external_event_signals_without_waiting_for_resume(self):
        control = TaskControl()
        event = threading.Event()
        control.pause()
        result = []
        _, done, errors = self.launch(control, lambda: result.append(wait_event(event, 10)))
        event.set()
        self.assertTrue(done.wait(1))
        self.assertEqual(result, [True])
        self.assertEqual(errors, [])

    def test_thread_binding_and_standard_sleep_are_isolated(self):
        control = TaskControl()
        control.pause()
        original_sleep = time.sleep
        _, done, _ = self.launch(control, checkpoint)
        self.assertIsNone(current_control())
        self.assertIs(time.sleep, original_sleep)
        with mock.patch("util.TaskControl.time.sleep") as ordinary_sleep:
            sleep(2)
            ordinary_sleep.assert_called_once_with(2)
        self.assertFalse(done.is_set())
        control.stop()

    def test_scope_restored_after_exception_and_nested_scope(self):
        outer, inner = TaskControl(), TaskControl()
        with task_scope(outer):
            with self.assertRaises(ValueError):
                with task_scope(inner):
                    self.assertIs(current_control(), inner)
                    raise ValueError()
            self.assertIs(current_control(), outer)
        self.assertIsNone(current_control())

    def test_finish_prevents_late_pause_and_new_task_starts_running(self):
        old = TaskControl()
        old.pause()
        old.finish()
        self.assertFalse(old.resume())
        self.assertFalse(old.pause())
        fresh = TaskControl()
        self.assertFalse(fresh.paused)
        self.assertEqual(fresh.checkpoint(), 0)

    def test_watchdog_freezes_while_paused_then_fires_once(self):
        now = [0.0]
        control = TaskControl(clock=lambda: now[0])
        fired = threading.Event()
        timer = ActiveTimer(10, fired.set, control=control)
        timer.start()
        self.addCleanup(lambda: (timer.cancel(), timer.join(1)))
        with control._condition:
            now[0] = 4
            control.pause()
            now[0] = 104
            control._condition.notify_all()
        self.assertFalse(fired.wait(0.05))
        control.resume()
        with control._condition:
            now[0] = 109
            control._condition.notify_all()
        self.assertFalse(fired.wait(0.05))
        with control._condition:
            now[0] = 110
            control._condition.notify_all()
        self.assertTrue(fired.wait(1))
        timer.join(1)
        self.assertFalse(timer.is_alive())
        self.assertTrue(control.stop_event.is_set())

    def test_cancel_or_stop_suppresses_paused_watchdog(self):
        for stop in (False, True):
            with self.subTest(stop=stop):
                control = TaskControl()
                control.pause()
                callback = mock.Mock()
                timer = ActiveTimer(0, callback, control=control)
                timer.start()
                control.stop() if stop else timer.cancel()
                timer.join(1)
                self.assertFalse(timer.is_alive())
                callback.assert_not_called()

    def test_watchdog_factory_uses_current_scope_only(self):
        with mock.patch("util.TaskControl.threading.Timer") as timer:
            watchdog(3, print)
            timer.assert_called_once()
        control = TaskControl()
        with task_scope(control):
            timer = watchdog(3, print)
        self.assertIsInstance(timer, ActiveTimer)
        self.assertIs(timer.control, control)


if __name__ == "__main__":
    unittest.main()
