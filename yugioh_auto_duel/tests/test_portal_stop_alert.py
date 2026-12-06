import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from duel_module.BaseDuel import AppearancePopupError, MapPageError
from gui.YugiohGUI import YugiohGUI, TaskCancelled


class PortalStopAlertTest(unittest.TestCase):
    def setUp(self):
        self.gui = YugiohGUI.__new__(YugiohGUI)
        self.gui.config = SimpleNamespace(yugioh_auto_duel_feishu_webhook_url="https://example.test/hook")
        self.gui.runtime_context = SimpleNamespace(duel_success_flag=True)
        self.gui.stop_flag = False
        self.gui.stop_event = threading.Event()
        self.prepare = mock.patch("gui.YugiohGUI.BaseDuel.prepare_task").start()
        self.portal_type = mock.patch("gui.YugiohGUI.PortalDuel").start()
        self.portal = self.portal_type.return_value
        self.portal.insufficient_items = False
        self.timer = mock.patch("gui.YugiohGUI.create_watchdog").start()
        self.alert = mock.patch("gui.YugiohGUI.send_feishu_alert").start()
        self.addCleanup(mock.patch.stopall)

    def run_portal(self):
        self.gui._run_worker(self.gui.worker_portal_duel, "传送门决斗", 3)

    def assert_stopped_and_alerted(self, reason):
        self.assertTrue(self.gui.stop_flag)
        self.assertTrue(self.gui.stop_event.is_set())
        self.alert.assert_called_once()
        message, webhook = self.alert.call_args.args
        self.assertIn("任务类型：传送门决斗", message)
        self.assertIn(reason, message)
        self.assertIn("发生时间：", message)
        self.assertEqual(webhook, self.gui.config.yugioh_auto_duel_feishu_webhook_url)

    def test_startup_and_runtime_errors_stop_and_alert_once(self):
        for startup in (True, False):
            for error_type in (RuntimeError, OSError, AppearancePopupError, MapPageError):
                with self.subTest(startup=startup, error=error_type.__name__):
                    self.gui.stop_flag = False
                    self.gui.stop_event.clear()
                    self.alert.reset_mock()
                    self.prepare.reset_mock(side_effect=True)
                    self.portal.duel.reset_mock(side_effect=True)
                    failing_call = self.prepare if startup else self.portal.duel
                    failing_call.side_effect = error_type("测试停止原因")

                    def deliver(*args):
                        self.assertTrue(self.gui.stop_event.is_set())
                        return False

                    self.alert.side_effect = deliver
                    self.run_portal()
                    self.assert_stopped_and_alerted("测试停止原因")
                    if startup:
                        self.portal.duel.assert_not_called()
                    else:
                        self.portal.duel.assert_called_once()
                        self.timer.return_value.cancel.assert_called()

    def test_constructor_failure_is_also_reported(self):
        self.portal_type.side_effect = RuntimeError("初始化失败")
        self.run_portal()
        self.assert_stopped_and_alerted("初始化失败")

    def test_failed_result_cannot_continue_or_log_completion(self):
        self.portal.duel.side_effect = lambda: setattr(self.gui.runtime_context, "duel_success_flag", False)
        with mock.patch("builtins.print") as output:
            self.run_portal()
        self.assert_stopped_and_alerted("第 1 次传送门决斗流程未成功完成")
        self.portal.duel.assert_called_once()
        self.assertNotIn(mock.call("第 1 次 传送门决斗 结束"), output.call_args_list)

    def test_timeout_followed_by_runtime_error_does_not_duplicate_alert(self):
        def time_out_then_fail():
            call = self.timer.call_args
            call.args[1](*call.kwargs["args"])
            raise OSError("停止时截图失败")

        self.portal.duel.side_effect = time_out_then_fail
        self.run_portal()
        self.assert_stopped_and_alerted("300 秒")
        self.portal.duel.assert_called_once()
        self.timer.return_value.cancel.assert_called_once()

    def test_normal_completion_is_quiet(self):
        self.run_portal()
        self.assertEqual(self.portal.duel.call_count, 3)
        self.alert.assert_not_called()

    def test_manual_cancellation_is_quiet(self):
        def stop():
            self.gui._request_stop()
            raise TaskCancelled()

        self.portal.duel.side_effect = stop
        self.run_portal()
        self.portal.duel.assert_called_once()
        self.alert.assert_not_called()


if __name__ == "__main__":
    unittest.main()
