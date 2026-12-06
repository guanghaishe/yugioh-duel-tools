import sys
import queue
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from gui.YugiohGUI import StdoutRedirector, TaskCancelled, YugiohGUI
from util import ClickUtils
from util.TaskControl import ActiveTimer, TaskControl, checkpoint, task_scope
from duel_module.CardJewelConverter import CardJewelConverter
from service.EventDispatcherService import EventDispatcherService


class Button:
    def __init__(self):
        self.state = {}
        self.threads = []

    def configure(self, **kwargs):
        self.state.update(kwargs)
        self.threads.append(threading.get_ident())


class GUIPauseTest(unittest.TestCase):
    def setUp(self):
        self.gui = YugiohGUI.__new__(YugiohGUI)
        self.gui.config = SimpleNamespace(save=mock.Mock())
        self.gui.runtime_context = SimpleNamespace()
        self.gui.stop_flag = False
        self.gui.stop_event = threading.Event()
        self.gui.task_control = TaskControl(self.gui.stop_event)
        self.gui.master = mock.Mock()
        self.gui.duel_thread = mock.Mock(is_alive=mock.Mock(return_value=True))
        self.gui.start_button = Button()
        self.gui.stop_button = Button()
        self.gui._set_task_buttons(True)

    def test_button_toggles_and_stop_while_paused_cannot_resume(self):
        for _ in range(3):
            self.gui.run_duel()
            self.assertTrue(self.gui.task_control.paused)
            self.assertEqual(self.gui.start_button.state, {"text": "继续", "state": "normal"})
            self.gui.run_duel()
            self.assertFalse(self.gui.task_control.paused)
            self.assertEqual(self.gui.start_button.state["text"], "暂停")
        self.gui.toggle_pause()
        self.gui.stop_duel()
        self.gui.toggle_pause()
        self.assertTrue(self.gui.stop_event.is_set())
        self.assertEqual(self.gui.start_button.state, {"text": "开始", "state": "disabled"})

    def test_stopping_poll_disables_merged_button_until_thread_exits(self):
        self.gui.task_control.stop()
        self.gui._wait_for_thread_stop(self.gui.duel_thread)
        self.assertEqual(self.gui.start_button.state, {"text": "开始", "state": "disabled"})
        self.gui.run_duel()
        self.assertFalse(self.gui.task_control.paused)
        self.gui.duel_thread.is_alive.return_value = False
        self.gui._wait_for_thread_stop(self.gui.duel_thread)
        self.assertEqual(self.gui.start_button.state, {"text": "开始", "state": "normal"})

    def test_finished_and_old_thread_callbacks_preserve_new_task(self):
        old = self.gui.duel_thread
        new = mock.Mock(is_alive=mock.Mock(return_value=True))
        self.gui.duel_thread = new
        self.gui._wait_for_thread_stop(old)
        self.gui.master.after.assert_not_called()
        self.assertIs(self.gui.duel_thread, new)
        new.is_alive.return_value = False
        self.gui._wait_for_thread_stop(new)
        self.assertIsNone(self.gui.duel_thread)
        self.assertIsNone(self.gui.task_control)
        self.assertEqual(self.gui.start_button.state, {"text": "开始", "state": "normal"})

    @mock.patch("gui.YugiohGUI.BaseDuel.prepare_task")
    def test_pause_before_worker_start_blocks_preparation_until_resume(self, prepare):
        control = self.gui.task_control
        control.pause()
        worker = mock.Mock()
        thread = threading.Thread(target=self.gui._run_worker, args=(worker, "模拟", 1, control))
        thread.start()
        self.addCleanup(lambda: (control.stop(), thread.join(1)))
        thread.join(0.05)
        self.assertTrue(thread.is_alive())
        prepare.assert_not_called()
        control.resume()
        thread.join(1)
        self.assertFalse(thread.is_alive())
        worker.assert_called_once_with("模拟", 1)
        # Worker never touches any widget, including its finally path.
        for button in (self.gui.start_button, self.gui.stop_button):
            self.assertEqual(button.threads, [threading.get_ident()])

    @mock.patch("gui.YugiohGUI.BaseDuel.prepare_task")
    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    def test_exception_or_cancel_finishes_controller_without_background_widget_changes(self, alert, prepare):
        for error in (ValueError("failed"), TaskCancelled()):
            with self.subTest(error=type(error).__name__):
                self.gui.stop_event = threading.Event()
                control = TaskControl(self.gui.stop_event)
                self.gui._run_worker(mock.Mock(side_effect=error), "模拟", 1, control)
                self.assertFalse(control.pause())
                self.assertFalse(control.resume())
        alert.assert_not_called()

    @mock.patch("gui.YugiohGUI.threading.Thread")
    def test_task_entries_create_fresh_controls_and_common_worker_scope(self, thread):
        entries = (
            "passer_duel", "portal_duel", "duelist_kingdom", "duelist_road",
            "duel_domination", "skill_get", "rescue_duel", "wave_duel",
            "tag_duel", "reward_extract", "card_convert", "gift_box_gems",
        )
        self.gui._sync_special_event_config = mock.Mock(return_value=True)
        self.gui._sync_return_world_idx = mock.Mock(return_value=True)
        self.gui.special_event_return_world_idx = mock.Mock()
        self.gui.passer_return_world_idx = mock.Mock()
        self.gui.portal_return_world_idx = mock.Mock()
        self.gui.portal_return_to_world = mock.Mock(get=mock.Mock(return_value=False))
        self.gui.duelist_road_switch_area = mock.Mock(get=mock.Mock(return_value=True))
        self.gui.duelist_road_laps_before_switch = mock.Mock(get=mock.Mock(return_value="2"))
        self.gui.rescue_duel_summons_per_rescue = mock.Mock(get=mock.Mock(return_value="1"))
        self.gui.rescue_duel_use_duel_disk = mock.Mock(get=mock.Mock(return_value=False))
        self.gui.use_duel_orb = mock.Mock(get=mock.Mock(return_value=False))
        previous = self.gui.task_control
        for entry in entries:
            with self.subTest(entry=entry):
                previous.pause()
                self.gui.duel_thread = None
                self.gui.duel_type = mock.Mock(get=mock.Mock(return_value=entry))
                self.gui.duel_times = mock.Mock(get=mock.Mock(return_value="2"))
                self.gui.run_duel()
                self.assertIsNot(previous, self.gui.task_control)
                self.assertFalse(self.gui.task_control.paused)
                self.assertFalse(self.gui.stop_event.is_set())
                self.assertEqual(self.gui.start_button.state, {"text": "暂停", "state": "normal"})
                kwargs = thread.call_args.kwargs
                self.assertEqual(kwargs["target"], self.gui._run_worker)
                self.assertEqual(kwargs["args"][0], getattr(self.gui, "worker_" + entry))
                self.assertIs(kwargs["args"][3], self.gui.task_control)
                self.assertEqual(kwargs["args"][2], 1 if entry in ("card_convert", "gift_box_gems") else 2)
                previous = self.gui.task_control

    def test_queued_stdout_never_updates_tk_on_worker_thread(self):
        widget = mock.Mock()
        redirect = StdoutRedirector(widget)
        writer = threading.Thread(target=lambda: redirect.write("后台日志\n"))
        writer.start()
        writer.join(1)
        widget.insert.assert_not_called()
        redirect._drain()
        widget.insert.assert_called_once_with("end", "后台日志\n")

    def test_stdout_flood_yields_back_to_tk_with_remaining_output_queued(self):
        widget = mock.Mock()
        redirect = StdoutRedirector(widget)
        for _ in range(1001):
            redirect.write("x")
        widget.after.reset_mock()
        redirect._drain()
        widget.insert.assert_called_once_with("end", "x" * 1000)
        widget.after.assert_called_once_with(50, redirect._drain)
        widget.insert.reset_mock()
        redirect._drain()
        widget.insert.assert_called_once_with("end", "x")

    def test_full_stdout_queue_drops_output_without_blocking_worker(self):
        widget = mock.Mock()
        redirect = StdoutRedirector(widget)
        redirect._messages = queue.Queue(maxsize=1)
        writer = threading.Thread(target=lambda: (redirect.write("first"), redirect.write("dropped")), daemon=True)
        writer.start()
        writer.join(1)
        self.assertFalse(writer.is_alive())
        self.assertEqual(redirect._messages.qsize(), 1)
        redirect._drain()
        widget.insert.assert_called_once_with("end", "first\n日志过多，已略过 1 条输出\n")
        self.assertEqual(redirect._dropped, 0)

    def make_timeout(self, kind, *, completed=False):
        done, timedout, lock = threading.Event(), threading.Event(), threading.Lock()
        if completed:
            done.set()
        if kind == "passer":
            callback = self.gui._handle_passer_duel_timeout
            args = ("路人决斗", 1, 2700, done, timedout, lock)
        else:
            callback = self.gui._handle_portal_duel_timeout
            args = ("传送门决斗", 1, done, timedout, lock)
        return ActiveTimer(0, callback, args=args, control=self.gui.task_control, claim_callback=True), timedout

    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    def test_expiry_claim_stops_before_notification_without_blocking_pause(self, alert):
        for kind in ("passer", "portal"):
            with self.subTest(kind=kind):
                self.gui.stop_event = threading.Event()
                self.gui.task_control = TaskControl(self.gui.stop_event)
                delivering, release = threading.Event(), threading.Event()
                alert.side_effect = lambda *args: (delivering.set(), release.wait(1))
                timer, timedout = self.make_timeout(kind)
                timer.start()
                self.assertTrue(delivering.wait(1))
                try:
                    self.assertTrue(timedout.is_set())
                    self.assertTrue(self.gui.stop_event.is_set())
                    # Forced notification scheduling gap: expiry already claimed
                    # stop, so pause cannot succeed and no control lock is held.
                    self.assertFalse(self.gui.task_control.pause())
                    self.assertFalse(self.gui.task_control.resume())
                finally:
                    release.set()
                    timer.join(1)
                self.assertFalse(timer.is_alive())
        self.assertEqual(alert.call_count, 2)

    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    def test_completion_or_stop_wins_before_expiry_claim(self, alert):
        for kind in ("passer", "portal"):
            self.gui.stop_event = threading.Event()
            self.gui.task_control = TaskControl(self.gui.stop_event)
            timer, timedout = self.make_timeout(kind, completed=True)
            timer.start()
            timer.join(1)
            self.assertFalse(timedout.is_set())
            self.assertFalse(self.gui.stop_event.is_set())
            timer, timedout = self.make_timeout(kind)
            self.gui.task_control.stop()
            timer.start()
            timer.join(1)
            self.assertFalse(timedout.is_set())
        alert.assert_not_called()


class PauseInputTest(unittest.TestCase):
    def test_unrecognized_event_dispatch_loop_honors_pause_resume_and_stop(self):
        for stop in (False, True):
            with self.subTest(stop=stop):
                control = TaskControl()
                control.pause()
                dispatcher = EventDispatcherService.__new__(EventDispatcherService)
                dispatcher.runtime_context = SimpleNamespace(special_event_file_name="unknown.png")
                finished = threading.Event()
                errors = []

                def run():
                    try:
                        with task_scope(control):
                            dispatcher.dispatchEvent()
                    except BaseException as exc:
                        errors.append(exc)
                    finally:
                        finished.set()

                # Stop after the first resumed iteration so this does not spin.
                def on_log(*args):
                    control.stop()

                with mock.patch("builtins.print", side_effect=on_log) as log:
                    worker = threading.Thread(target=run, daemon=True)
                    worker.start()
                    try:
                        self.assertFalse(finished.wait(0.05))
                        log.assert_not_called()
                        control.stop() if stop else control.resume()
                        self.assertTrue(finished.wait(1))
                        self.assertIsInstance(errors[0], TaskCancelled)
                        if stop:
                            log.assert_not_called()
                        else:
                            log.assert_called_once()
                    finally:
                        control.stop()
                        worker.join(1)
                    self.assertFalse(worker.is_alive())

    def test_image_click_refreshes_capture_after_pause(self):
        control = TaskControl()
        old, fresh = SimpleNamespace(x=1, y=2), SimpleNamespace(x=3, y=4)
        captured, clicked = threading.Event(), threading.Event()

        def locate(*args, **kwargs):
            if not captured.is_set():
                control.pause()
                captured.set()
                return old
            return fresh

        with mock.patch.object(ClickUtils.pyautogui, "ImageNotFoundException", RuntimeError), \
                mock.patch.object(ClickUtils.pyautogui, "locateCenterOnScreen", side_effect=locate) as capture, \
                mock.patch.object(ClickUtils.pyautogui, "click", side_effect=lambda *a, **k: clicked.set()) as click, \
                mock.patch.object(ClickUtils, "task_sleep"):
            def run():
                with task_scope(control):
                    ClickUtils.click_by_img("target.png")
            worker = threading.Thread(target=run, daemon=True)
            worker.start()
            self.assertTrue(captured.wait(1))
            self.assertFalse(clicked.wait(0.05))
            control.resume()
            worker.join(1)
            self.assertFalse(worker.is_alive())
            self.assertEqual(capture.call_count, 2)
            self.assertEqual(click.call_args.args[:2], (3, 4))

    def test_card_selection_pauses_mid_grid_and_continues_without_repeating(self):
        control = TaskControl()
        adapter = mock.Mock()
        paused = threading.Event()
        points = []

        def click(point):
            points.append(point)
            if len(points) == 3:
                control.pause()
                paused.set()
            return True

        adapter.click_pixel.side_effect = click
        converter = CardJewelConverter(vision=mock.Mock(), input_adapter=adapter, logger=mock.Mock())
        results, errors = [], []

        def run():
            try:
                with task_scope(control):
                    results.append(converter.run_selection(control.stop_event, start_on_selection=True))
            except BaseException as exc:
                errors.append(exc)

        # Preserve the real card event-wait path while shortening the batch.
        with mock.patch("duel_module.CardJewelConverter.Constants.SELECTION_SCROLL_WAIT_SECONDS", 0), \
                mock.patch("duel_module.CardJewelConverter.Constants.SELECTION_CLICK_WAIT_SECONDS", 0), \
                mock.patch("duel_module.CardJewelConverter.Constants.SELECTION_SUBMIT_WAIT_SECONDS", 0):
            worker = threading.Thread(target=run, daemon=True)
            worker.start()
            self.assertTrue(paused.wait(1))
            self.assertEqual(len(points), 3)
            control.resume()
            worker.join(1)
            self.assertFalse(worker.is_alive())
        self.assertEqual(errors, [])
        self.assertTrue(results[0].submitted)
        self.assertEqual(results[0].clicked_copies, 30)
        self.assertEqual(len(points), 31)
        self.assertEqual(len(set(points[:30])), 30)


if __name__ == "__main__":
    unittest.main()
