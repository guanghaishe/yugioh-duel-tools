import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from duel_module.PasserDuelV2 import (  # noqa: E402
    PASSER_NO_OUTPUT_ALERT_LIMIT,
    PASSER_NO_OUTPUT_ALERT_THRESHOLD,
    PasserDuelV2,
)
from duel_module.BaseDuel import AppearancePopupError, MapPageError  # noqa: E402
from gui.YugiohGUI import (  # noqa: E402
    TaskCancelled,
    YugiohGUI,
)
from config.Config import Config  # noqa: E402


class PasserDuelAlertTest(unittest.TestCase):
    def setUp(self):
        self.config = SimpleNamespace(
            if_special_event_duel=False,
            use_duel_orb=False,
            duel_orb_count=0,
            passer_duel_return_world_idx=1,
            yugioh_auto_duel_feishu_webhook_url="https://example.test/hook/project",
        )
        self.runtime_context = SimpleNamespace(special_event_file_name=None, duel_success_flag=True)
        popup_patch = mock.patch.object(PasserDuelV2, "_dismiss_appearance_popup")
        self.dismiss_popup = popup_patch.start()
        self.addCleanup(popup_patch.stop)
        page_patch = mock.patch.object(
            PasserDuelV2, "_ensure_map_page", side_effect=lambda target: self.dismiss_popup()
        )
        self.ensure_map_page = page_patch.start()
        self.addCleanup(page_patch.stop)
        with mock.patch.object(PasserDuelV2, "init_passer_list", return_value=[]), \
                mock.patch.object(PasserDuelV2, "init_exclamation_mark_list", return_value=[]), \
                mock.patch("duel_module.PasserDuelV2.EventDispatcherService"):
            self.duel = PasserDuelV2(self.config, self.runtime_context)

    def test_no_output_alert_constants_match_business_rule(self):
        self.assertEqual(PASSER_NO_OUTPUT_ALERT_THRESHOLD, 6)
        self.assertEqual(PASSER_NO_OUTPUT_ALERT_LIMIT, 15)

    @mock.patch("duel_module.PasserDuelV2.EventUtils.get_activity_file_name", return_value=None)
    def test_unclaimed_popup_failure_stops_before_rescan_or_passer_search(self, find_activity):
        self.config.if_special_event_duel = True
        self.dismiss_popup.side_effect = AppearancePopupError("弹窗无法关闭")
        self.duel.get_passer_loc = mock.Mock()
        with self.assertRaises(AppearancePopupError):
            self.duel.run()
        find_activity.assert_called_once_with()
        self.duel.get_passer_loc.assert_not_called()
        self.duel.eventDispatcherService.dispatchEvent.assert_not_called()

    @mock.patch("duel_module.PasserDuelV2.send_feishu_alert")
    def test_no_output_alerts_have_exact_5_6_20_21_boundaries(self, send_alert):
        for _ in range(5):
            self.duel._record_run_result(0, 0)

        self.assertEqual(self.duel.consecutive_no_output_runs, 5)
        self.assertEqual(self.duel.no_output_alerts_sent, 0)
        send_alert.assert_not_called()

        self.duel._record_run_result(0, 0)

        self.assertEqual(self.duel.consecutive_no_output_runs, 6)
        self.assertEqual(self.duel.no_output_alerts_sent, 1)
        self.assertEqual(send_alert.call_count, 1)
        sixth_run_message = send_alert.call_args.args[0]
        self.assertIn("告警阈值：连续 6 次任务无产出", sixth_run_message)
        self.assertIn("异常条件：连续 6 次任务无产出", sixth_run_message)
        self.assertIn("本周期告警：第 1 次（上限 15 次）", sixth_run_message)

        for _ in range(14):
            self.duel._record_run_result(0, 0)

        self.assertEqual(self.duel.consecutive_no_output_runs, 20)
        self.assertEqual(self.duel.no_output_alerts_sent, 15)
        self.assertEqual(send_alert.call_count, 15)
        twentieth_run_message = send_alert.call_args.args[0]
        self.assertIn("异常条件：连续 20 次任务无产出", twentieth_run_message)
        self.assertIn("本周期告警：第 15 次（上限 15 次）", twentieth_run_message)
        self.assertIn("清理路人 0 个，拾取钥匙 0 把", twentieth_run_message)
        self.assertIn("发生时间：", twentieth_run_message)

        self.duel._record_run_result(0, 0)

        self.assertEqual(self.duel.consecutive_no_output_runs, 21)
        self.assertEqual(self.duel.no_output_alerts_sent, 15)
        self.assertEqual(send_alert.call_count, 15)

    @mock.patch("duel_module.PasserDuelV2.send_feishu_alert")
    def test_passer_output_resets_cycle_and_starts_alert_number_from_one(self, send_alert):
        for _ in range(20):
            self.duel._record_run_result(0, 0)

        self.assertEqual(send_alert.call_count, 15)
        self.duel._record_run_result(1, 0)
        self.assertEqual(self.duel.consecutive_no_output_runs, 0)
        self.assertEqual(self.duel.no_output_alerts_sent, 0)

        for _ in range(5):
            self.duel._record_run_result(0, 0)

        self.assertEqual(send_alert.call_count, 15)
        self.assertEqual(self.duel.consecutive_no_output_runs, 5)
        self.assertEqual(self.duel.no_output_alerts_sent, 0)

        self.duel._record_run_result(0, 0)

        self.assertEqual(send_alert.call_count, 16)
        self.assertEqual(self.duel.consecutive_no_output_runs, 6)
        self.assertEqual(self.duel.no_output_alerts_sent, 1)
        self.assertIn("异常条件：连续 6 次任务无产出", send_alert.call_args.args[0])
        self.assertIn("本周期告警：第 1 次（上限 15 次）", send_alert.call_args.args[0])

    @mock.patch("duel_module.PasserDuelV2.send_feishu_alert")
    def test_key_output_resets_empty_run_state(self, send_alert):
        for _ in range(6):
            self.duel._record_run_result(0, 0)
        send_alert.assert_called_once()
        self.assertEqual(self.duel.no_output_alerts_sent, 1)

        self.duel._record_run_result(0, 2)
        self.assertEqual(self.duel.consecutive_no_output_runs, 0)
        self.assertEqual(self.duel.no_output_alerts_sent, 0)

        for _ in range(5):
            self.duel._record_run_result(0, 0)

        send_alert.assert_called_once()
        self.assertEqual(
            self.duel.consecutive_no_output_runs,
            5,
        )
        self.assertEqual(self.duel.last_passer_count, 0)
        self.assertEqual(self.duel.last_key_count, 0)

        self.duel._record_run_result(0, 0)
        self.assertEqual(send_alert.call_count, 2)
        self.assertIn("本周期告警：第 1 次", send_alert.call_args.args[0])

    @mock.patch("duel_module.PasserDuelV2.task_sleep")
    @mock.patch("duel_module.PasserDuelV2.DuelUtils.change_world", return_value=True)
    @mock.patch("duel_module.PasserDuelV2.DuelUtils.get_world_change_loc", return_value=None)
    @mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_img")
    @mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location")
    @mock.patch("duel_module.PasserDuelV2.CommonUtils.click_retry")
    def test_run_records_cleaned_passer_count(
        self,
        click_retry,
        click_by_location,
        click_by_img,
        get_world_change_loc,
        change_world,
        sleep,
    ):
        passer_location = object()
        self.duel.get_exclamation_mark_loc = mock.Mock(return_value=None)
        self.duel.duel = mock.Mock()

        def find_passer(**kwargs):
            return next(passer_locations)

        passer_locations = iter([passer_location, None])
        self.duel.get_passer_loc = mock.Mock(side_effect=find_passer)

        self.duel.run()

        self.assertEqual(self.duel.last_passer_count, 1)
        self.assertEqual(self.duel.last_key_count, 0)
        self.duel.duel.assert_called_once_with()
        self.assertEqual(
            self.ensure_map_page.call_args_list,
            [mock.call("world"), mock.call("world"), mock.call("world"),
             mock.call("home"), mock.call("world")],
        )

    @mock.patch("duel_module.PasserDuelV2.task_sleep")
    @mock.patch("duel_module.PasserDuelV2.DuelUtils.get_hao_loc", return_value=object())
    @mock.patch("duel_module.PasserDuelV2.DuelUtils.change_world", return_value=True)
    @mock.patch("duel_module.PasserDuelV2.DuelUtils.get_world_change_loc", return_value=None)
    @mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_img")
    @mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location")
    @mock.patch("duel_module.PasserDuelV2.CommonUtils.click_retry")
    def test_run_records_picked_key_count(
        self,
        click_retry,
        click_by_location,
        click_by_img,
        get_world_change_loc,
        change_world,
        get_hao_loc,
        sleep,
    ):
        key_location = object()
        self.duel.get_passer_loc = mock.Mock(return_value=None)
        self.duel.get_exclamation_mark_loc = mock.Mock(
            side_effect=[key_location, None, None, None, None, None]
        )

        self.duel.run()

        self.assertEqual(self.duel.last_passer_count, 0)
        self.assertEqual(self.duel.last_key_count, 1)
        self.assertEqual(
            self.ensure_map_page.call_args_list,
            [mock.call("world"), mock.call("world"), mock.call("home"), mock.call("home"), mock.call("world")],
        )

    @mock.patch("duel_module.PasserDuelV2.task_sleep")
    @mock.patch("duel_module.PasserDuelV2.DuelUtils.get_hao_loc", return_value=None)
    @mock.patch("duel_module.PasserDuelV2.DuelUtils.change_world", return_value=True)
    @mock.patch("duel_module.PasserDuelV2.DuelUtils.get_world_change_loc", return_value=None)
    @mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location")
    @mock.patch("duel_module.PasserDuelV2.CommonUtils.click_retry")
    def test_key_confirmation_clears_popup_before_each_poll_and_is_bounded(
        self, retry, click, world_change, change_world, get_hao, sleep
    ):
        self.duel.get_passer_loc = mock.Mock(return_value=None)
        self.duel.get_exclamation_mark_loc = mock.Mock(return_value=object())
        self.duel.KEY_CONFIRM_MAX_ATTEMPTS = 2
        checks = []
        self.dismiss_popup.side_effect = lambda: checks.append("popup")
        get_hao.side_effect = lambda **kwargs: checks.append("hao")
        with self.assertRaisesRegex(MapPageError, "钥匙领取确认超时"):
            self.duel.run()
        self.assertEqual(get_hao.call_count, 2)
        self.assertEqual(checks[-4:], ["popup", "hao", "popup", "hao"])
        self.assertFalse(self.runtime_context.duel_success_flag)
        get_hao.assert_called_with(raise_on_error=True)

    def test_failed_world_recovery_does_not_scan_or_record_empty_output(self):
        self.ensure_map_page.side_effect = MapPageError("无法确认 WORLD 页面")
        self.duel.get_passer_loc = mock.Mock()
        self.duel._record_run_result = mock.Mock()
        with self.assertRaises(MapPageError):
            self.duel.run()
        self.duel.get_passer_loc.assert_not_called()
        self.duel._record_run_result.assert_not_called()

    def test_key_input_or_capture_failure_does_not_scan_again_or_record_success(self):
        for clicks, error, message in (
            ([False], None, "点击钥匙失败"),
            ([True, False], None, "点击钥匙领取确认失败"),
            ([True], OSError("capture failed"), "钥匙领取确认识别异常"),
        ):
            with self.subTest(message=message), \
                    mock.patch("duel_module.PasserDuelV2.DuelUtils.get_world_change_loc", return_value=None), \
                    mock.patch("duel_module.PasserDuelV2.DuelUtils.change_world", return_value=True), \
                    mock.patch("duel_module.PasserDuelV2.CommonUtils.click_retry"), \
                    mock.patch("duel_module.PasserDuelV2.task_sleep"), \
                    mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location", side_effect=clicks), \
                    mock.patch("duel_module.PasserDuelV2.DuelUtils.get_hao_loc", return_value=object(), side_effect=error):
                self.duel.get_passer_loc = mock.Mock(return_value=None)
                self.duel.get_exclamation_mark_loc = mock.Mock(return_value=object())
                self.duel._record_run_result = mock.Mock()
                with self.assertRaisesRegex(MapPageError, message):
                    self.duel.run()
                self.duel.get_exclamation_mark_loc.assert_called_once_with(map_confirmed=True)
                self.duel._record_run_result.assert_not_called()
                self.assertFalse(self.runtime_context.duel_success_flag)


class PasserDuelGUITest(unittest.TestCase):
    def setUp(self):
        self.gui = YugiohGUI.__new__(YugiohGUI)
        self.gui.config = SimpleNamespace(
            yugioh_auto_duel_feishu_webhook_url="https://example.test/hook/project",
            passer_duel_first_run_timeout_minutes=Config.passer_duel_first_run_timeout_minutes,
            passer_duel_subsequent_run_timeout_minutes=Config.passer_duel_subsequent_run_timeout_minutes,
        )
        self.gui.runtime_context = SimpleNamespace()
        self.gui.stop_flag = False
        self.gui.stop_event = threading.Event()

    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    @mock.patch("gui.YugiohGUI.BaseDuel.prepare_task")
    @mock.patch("gui.YugiohGUI.time.strftime", return_value="2026-10-18 12:34:56")
    def test_startup_map_failure_alerts_after_stopping_even_if_delivery_fails(
        self, strftime, prepare_task, send_alert
    ):
        reason = "无法确认 HOME / WORLD 页面，识别结果不明确"
        prepare_task.side_effect = MapPageError(reason)
        worker = mock.Mock()
        original_sleep = time.sleep

        def notify(message, webhook):
            self.assertTrue(self.gui.stop_flag)
            self.assertTrue(self.gui.stop_event.is_set())
            return False

        send_alert.side_effect = notify
        self.gui._run_worker(worker, "路人决斗", 3)

        worker.assert_not_called()
        send_alert.assert_called_once_with(
            "任务类型：路人决斗\n"
            "异常条件：HOME / WORLD 页面流程异常，任务已停止\n"
            f"停止原因：{reason}\n"
            "发生时间：2026-10-18 12:34:56",
            self.gui.config.yugioh_auto_duel_feishu_webhook_url,
        )
        self.assertTrue(self.gui.stop_flag)
        self.assertTrue(self.gui.stop_event.is_set())
        self.assertIs(time.sleep, original_sleep)

    @mock.patch("gui.YugiohGUI.BaseDuel.prepare_task")
    def test_runtime_map_failure_alerts_once_and_cancels_watchdog(self, prepare_task):
        for page in ("HOME", "WORLD"):
            with self.subTest(page=page), \
                    mock.patch("gui.YugiohGUI.PasserDuelV2") as passer_duel_type, \
                    mock.patch("gui.YugiohGUI.create_watchdog") as timer_type, \
                    mock.patch("gui.YugiohGUI.send_feishu_alert") as send_alert:
                self.gui.stop_flag = False
                self.gui.stop_event.clear()
                reason = f"无法确认 {page} 页面，恢复失败"
                passer_duel_type.return_value.run.side_effect = MapPageError(reason)
                original_sleep = time.sleep

                def notify(*args):
                    self.assertTrue(self.gui.stop_flag)
                    self.assertTrue(self.gui.stop_event.is_set())
                    timer_type.return_value.cancel.assert_called_once_with()
                    return False

                send_alert.side_effect = notify
                self.gui._run_worker(self.gui.worker_passer_duel, "路人决斗", 3)

                passer_duel_type.return_value.run.assert_called_once_with()
                timer_type.assert_called_once()
                timer_type.return_value.start.assert_called_once_with()
                send_alert.assert_called_once()
                message, webhook = send_alert.call_args.args
                self.assertIn("任务类型：路人决斗", message)
                self.assertIn("HOME / WORLD 页面流程异常", message)
                self.assertIn(f"停止原因：{reason}", message)
                self.assertRegex(message, r"发生时间：\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
                self.assertEqual(webhook, self.gui.config.yugioh_auto_duel_feishu_webhook_url)
                # 即使已取消的回调被调度，也不能再次发送超时告警。
                timer_call = timer_type.call_args
                timer_call.args[1](*timer_call.kwargs["args"])
                send_alert.assert_called_once()
                self.assertIs(time.sleep, original_sleep)

    @mock.patch("gui.YugiohGUI.BaseDuel.prepare_task")
    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    @mock.patch("gui.YugiohGUI.create_watchdog")
    @mock.patch("gui.YugiohGUI.PasserDuelV2")
    @mock.patch("gui.YugiohGUI.PortalDuel")
    def test_portal_exhaustion_does_not_start_fallback_or_report_map_failure(
        self, portal_duel_type, passer_duel_type, timer_type, send_alert, prepare_task
    ):
        self.gui.config.portal_duel_clean_passer_on_insufficient_items = True
        portal_duel_type.return_value.insufficient_items = True
        passer_duel_type.return_value.run.side_effect = MapPageError("无法确认 WORLD 页面")
        portal_timer, passer_timer = mock.Mock(), mock.Mock()
        timer_type.side_effect = [portal_timer, passer_timer]

        self.gui._run_worker(self.gui.worker_portal_duel, "传送门决斗", 3)

        portal_duel_type.return_value.duel.assert_called_once_with()
        passer_duel_type.assert_not_called()
        portal_timer.cancel.assert_called_once_with()
        passer_timer.start.assert_not_called()
        send_alert.assert_called_once()
        self.assertIn("任务类型：传送门决斗", send_alert.call_args.args[0])
        self.assertIn("钥匙或活动物品数量不足", send_alert.call_args.args[0])
        self.assertTrue(self.gui.stop_flag)
        self.assertTrue(self.gui.stop_event.is_set())

    @mock.patch("gui.YugiohGUI.BaseDuel.prepare_task")
    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    def test_normal_completion_manual_stop_and_popup_failure_do_not_alert(
        self, send_alert, prepare_task
    ):
        for error in (None, TaskCancelled(), AppearancePopupError("弹窗未消失")):
            with self.subTest(error=type(error).__name__):
                self.gui.stop_flag = False
                self.gui.stop_event.clear()

                def worker(*args):
                    if isinstance(error, TaskCancelled):
                        self.gui.stop_flag = True
                        self.gui.stop_event.set()
                        from util.TaskControl import sleep
                        sleep(1)
                    if error is not None:
                        raise error

                original_sleep = time.sleep
                self.gui._run_worker(worker, "路人决斗", 1)
                send_alert.assert_not_called()
                self.assertIs(time.sleep, original_sleep)
                self.assertEqual(self.gui.stop_flag, error is not None)
                self.assertEqual(self.gui.stop_event.is_set(), error is not None)

    def test_passer_timeout_defaults_distinguish_first_and_later_runs(self):
        self.assertEqual(Config.passer_duel_first_run_timeout_minutes, 45)
        self.assertEqual(Config.passer_duel_subsequent_run_timeout_minutes, 15)

    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    @mock.patch("gui.YugiohGUI.create_watchdog")
    def test_configured_timeouts_drive_watchdog_log_and_alert(self, timer_type, send_alert):
        self.gui.config.passer_duel_first_run_timeout_minutes = 60
        self.gui.config.passer_duel_subsequent_run_timeout_minutes = 20

        def fire_watchdog():
            timer_call = timer_type.call_args
            timer_call.args[1](*timer_call.kwargs["args"])

        timer_type.return_value.start.side_effect = fire_watchdog
        for run_number, minutes, seconds in ((1, 60, 3600), (2, 20, 1200)):
            with self.subTest(run_number=run_number), mock.patch("builtins.print") as log:
                self.gui.stop_flag = False
                self.gui.stop_event.clear()
                send_alert.reset_mock()
                self.assertTrue(self.gui._run_passer_cleanup_with_watchdog(
                    mock.Mock(), "路人决斗", run_number
                ))
                self.assertEqual(timer_type.call_args.args[0], seconds)
                self.assertTrue(self.gui.stop_event.is_set())
                log.assert_called_with(
                    f"第 {run_number} 次 路人决斗 超过 {minutes} 分钟，已请求停止"
                )
                send_alert.assert_called_once()
                self.assertIn(f"{minutes} 分钟", send_alert.call_args.args[0])
                self.assertIn(f"{seconds} 秒", send_alert.call_args.args[0])

    @mock.patch("gui.YugiohGUI.task_sleep")
    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    @mock.patch("gui.YugiohGUI.create_watchdog")
    @mock.patch("gui.YugiohGUI.PasserDuelV2")
    def test_worker_starts_and_cancels_forty_five_minute_watchdog_for_first_run(
        self,
        passer_duel_type,
        timer_type,
        send_alert,
        sleep,
    ):
        self.gui.worker_passer_duel("路人决斗", 1)

        sleep.assert_not_called()
        self.assertEqual(timer_type.call_args.args[0], 2700)
        timer_type.return_value.start.assert_called_once_with()
        timer_type.return_value.cancel.assert_called_once_with()
        send_alert.assert_not_called()

    @mock.patch("gui.YugiohGUI.task_sleep")
    @mock.patch("gui.YugiohGUI.create_watchdog")
    @mock.patch("gui.YugiohGUI.PasserDuelV2")
    def test_each_run_uses_an_independent_watchdog(
        self,
        passer_duel_type,
        timer_type,
        sleep,
    ):
        first_watchdog = mock.Mock()
        second_watchdog = mock.Mock()
        third_watchdog = mock.Mock()
        timer_type.side_effect = [first_watchdog, second_watchdog, third_watchdog]

        self.gui.worker_passer_duel("路人决斗", 3)

        self.assertEqual(sleep.call_args_list, [mock.call(1)] * 240)
        self.assertEqual(passer_duel_type.return_value.run.call_count, 3)
        self.assertEqual(timer_type.call_count, 3)
        self.assertEqual(timer_type.call_args_list[0].args[0], 2700)
        self.assertEqual(timer_type.call_args_list[1].args[0], 900)
        self.assertEqual(timer_type.call_args_list[2].args[0], 900)
        first_watchdog.start.assert_called_once_with()
        first_watchdog.cancel.assert_called_once_with()
        second_watchdog.start.assert_called_once_with()
        second_watchdog.cancel.assert_called_once_with()
        third_watchdog.start.assert_called_once_with()
        third_watchdog.cancel.assert_called_once_with()
        first_args = timer_type.call_args_list[0].kwargs["args"]
        second_args = timer_type.call_args_list[1].kwargs["args"]
        third_args = timer_type.call_args_list[2].kwargs["args"]
        self.assertEqual(first_args[1], 1)
        self.assertEqual(first_args[2], 2700)
        self.assertEqual(second_args[1], 2)
        self.assertEqual(second_args[2], 900)
        self.assertEqual(third_args[1], 3)
        self.assertEqual(third_args[2], 900)
        self.assertIsNot(first_args[3], second_args[3])
        self.assertIsNot(first_args[4], second_args[4])
        self.assertIsNot(first_args[5], second_args[5])
        self.assertIsNot(second_args[3], third_args[3])
        self.assertIsNot(second_args[4], third_args[4])
        self.assertIsNot(second_args[5], third_args[5])

    @mock.patch("gui.YugiohGUI.create_watchdog")
    @mock.patch("gui.YugiohGUI.PasserDuelV2")
    def test_worker_cancels_watchdog_when_run_raises(
        self,
        passer_duel_type,
        timer_type,
    ):
        passer_duel_type.return_value.run.side_effect = RuntimeError("测试异常")

        with self.assertRaises(RuntimeError):
            self.gui.worker_passer_duel("路人决斗", 1)

        timer_type.return_value.cancel.assert_called_once_with()

    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    def test_timeout_callback_alerts_once_and_requests_stop(self, send_alert):
        send_alert.return_value = False
        completed_event = threading.Event()
        timeout_event = threading.Event()
        state_lock = threading.Lock()

        self.gui._handle_passer_duel_timeout(
            "路人决斗",
            2,
            900,
            completed_event,
            timeout_event,
            state_lock,
        )
        self.gui._handle_passer_duel_timeout(
            "路人决斗",
            2,
            900,
            completed_event,
            timeout_event,
            state_lock,
        )

        self.assertTrue(self.gui.stop_flag)
        self.assertTrue(self.gui.stop_event.is_set())
        self.assertTrue(timeout_event.is_set())
        send_alert.assert_called_once()
        self.assertIn("任务类型：清理路人", send_alert.call_args.args[0])
        self.assertIn("任务来源：路人决斗", send_alert.call_args.args[0])
        self.assertIn("15 分钟", send_alert.call_args.args[0])
        self.assertIn("900 秒", send_alert.call_args.args[0])
        self.assertIn("发生时间：", send_alert.call_args.args[0])

    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    @mock.patch("gui.YugiohGUI.create_watchdog")
    @mock.patch("gui.YugiohGUI.PasserDuelV2")
    def test_timed_out_run_does_not_continue_to_next_round(
        self,
        passer_duel_type,
        timer_type,
        send_alert,
    ):
        def fire_watchdog():
            timer_call = timer_type.call_args
            timer_call.args[1](*timer_call.kwargs["args"])

        timer_type.return_value.start.side_effect = fire_watchdog

        self.gui.worker_passer_duel("路人决斗", 2)

        passer_duel_type.return_value.run.assert_called_once_with()
        timer_type.assert_called_once()
        send_alert.assert_called_once()
        self.assertTrue(self.gui.stop_flag)
        self.assertTrue(self.gui.stop_event.is_set())

    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    def test_completed_run_ignores_late_timeout_callback(self, send_alert):
        completed_event = threading.Event()
        completed_event.set()

        self.gui._handle_passer_duel_timeout(
            "路人决斗",
            1,
            2700,
            completed_event,
            threading.Event(),
            threading.Lock(),
        )

        self.assertFalse(self.gui.stop_flag)
        self.assertFalse(self.gui.stop_event.is_set())
        send_alert.assert_not_called()


if __name__ == "__main__":
    unittest.main()
