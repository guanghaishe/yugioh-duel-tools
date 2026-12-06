"""Observed world-return transitions: no success from a click alone."""
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())
from util import DuelUtils
from util.TaskControl import TaskCancelled
from duel_module.BaseDuel import MapPageError
from duel_module.PasserDuelV2 import PasserDuelV2

OPENER, TARGET, RETRY = (10, 20), (30, 40), (50, 60)


def scene(mode=None, overlay=None, selected=None, worlds=(1, 3), opener=OPENER):
    return NS(page=NS(mode=mode, overlay=overlay, world_menu=opener,
                      overlay_action=RETRY, summary=overlay or mode or "未知"),
              selected_world=selected,
              worlds={i: NS(score=0.95, point=TARGET, scale=1.0) for i in worlds})


class ChangeWorldTest(unittest.TestCase):
    def setUp(self):
        self.read = mock.patch.object(DuelUtils.MapPageDetector, "read_world_selection", create=True).start()
        self.click = mock.patch.object(DuelUtils.ClickUtils, "click_by_location", return_value=True).start()
        self.esc = mock.patch.object(DuelUtils.ClickUtils, "press_key", return_value=True).start()
        mock.patch.object(DuelUtils, "task_sleep").start()
        self.addCleanup(mock.patch.stopall)
        self.output = io.StringIO()
        self.log = redirect_stdout(self.output)
        self.log.__enter__()
        self.addCleanup(self.log.__exit__, None, None, None)

    def run_scenes(self, scenes, target=3):
        values = iter(scenes)
        last = scenes[-1]
        self.read.side_effect = lambda **kwargs: next(values, last)
        return DuelUtils.change_world(target)

    def test_click_reopen_verify_and_close(self):
        self.assertTrue(self.run_scenes([scene("world"), scene(overlay="world_selector", selected=1),
                                        scene("world"), scene(overlay="world_selector", selected=3),
                                        scene("world")]))
        self.assertEqual(self.click.call_args_list, [mock.call(OPENER), mock.call(TARGET), mock.call(OPENER), mock.call(OPENER)])
        self.esc.assert_not_called()
        self.assertIn("已成功返回世界 3", self.output.getvalue())

    def test_already_selected_does_not_click_target(self):
        self.assertTrue(self.run_scenes([scene(overlay="world_selector", selected=3), scene("home")]))
        self.click.assert_called_once_with(OPENER)
        self.esc.assert_not_called()

    def test_close_reuses_open_button_when_menu_observation_lacks_it(self):
        selector = scene(overlay="world_selector", selected=3, opener=None)
        self.assertTrue(self.run_scenes([scene("world"), selector, scene("world")]))
        self.assertEqual(self.click.call_args_list, [mock.call(OPENER), mock.call(OPENER)])

    def test_no_menu_button_does_not_guess_or_press_escape(self):
        self.assertFalse(self.run_scenes([scene(overlay="world_selector", selected=3, opener=None)]))
        self.click.assert_not_called()
        self.esc.assert_not_called()

    def test_each_of_nine_world_ids_can_be_verified(self):
        for world_id in range(1, 10):
            with self.subTest(world_id=world_id):
                self.click.reset_mock()
                self.esc.reset_mock()
                self.assertTrue(self.run_scenes([
                    scene(overlay="world_selector", selected=world_id, worlds=tuple(range(1, 10))),
                    scene("world")], target=world_id))
                self.click.assert_called_once_with(OPENER)
                self.esc.assert_not_called()

    def test_missing_target_is_logged_and_retried(self):
        self.assertTrue(self.run_scenes([scene(overlay="world_selector", worlds=(1, 2)),
                                        scene(overlay="world_selector", selected=3), scene("world")]))
        self.click.assert_called_once_with(OPENER)
        self.assertIn("未能找到值为 3 的图标", self.output.getvalue())
        self.assertIn("3(GX)=未找到", self.output.getvalue())

    def test_persistent_missing_target_stops_without_click(self):
        self.assertFalse(self.run_scenes([scene(overlay="world_selector", worlds=(1, 2))]))
        self.assertEqual(self.read.call_count, DuelUtils.WORLD_CHANGE_MAX_ATTEMPTS)
        self.click.assert_not_called()
        self.assertNotIn("已成功返回", self.output.getvalue())

    def test_wrong_selected_world_after_click_never_claims_success(self):
        self.assertFalse(self.run_scenes([scene(overlay="world_selector", selected=1)]))
        self.click.assert_called_once_with(TARGET)
        self.esc.assert_not_called()

    def test_ignored_menu_open_does_not_toggle_again(self):
        self.assertFalse(self.run_scenes([scene("world")]))
        self.click.assert_called_once_with(OPENER)

    def test_unknown_page_or_missing_opener_blocks_inputs(self):
        for state in (scene(), scene("world", opener=None), scene(overlay="dialogue")):
            with self.subTest(state=state):
                self.assertFalse(self.run_scenes([state]))
        self.click.assert_not_called()

    def test_menu_toggle_click_must_be_observed_to_close(self):
        self.assertFalse(self.run_scenes([scene(overlay="world_selector", selected=3)]))
        self.click.assert_called_once_with(OPENER)
        self.assertNotIn("已成功返回", self.output.getvalue())

    def test_network_recovery_refreshes_ordinary_budget(self):
        unknowns = [scene()] * (DuelUtils.WORLD_CHANGE_MAX_ATTEMPTS - 1)
        self.assertTrue(self.run_scenes(unknowns + [scene(overlay="network_retry"),
                          scene("world"), scene(overlay="world_selector", selected=3), scene("world")]))
        self.assertEqual(self.click.call_args_list, [mock.call(RETRY), mock.call(OPENER), mock.call(OPENER)])

    def test_network_budget_does_not_reset_on_interleaved_unknowns(self):
        states = []
        for _ in range(DuelUtils.WORLD_CHANGE_NETWORK_MAX_ATTEMPTS):
            states += [scene(), scene(overlay="network_retry")]
        states += [scene(overlay="network_retry")]
        self.assertFalse(self.run_scenes(states))
        self.assertEqual(self.click.call_count, 15)
        self.assertIn("网络重试次数耗尽", self.output.getvalue())

    def test_retry_after_verification_requires_new_selected_proof(self):
        self.assertFalse(self.run_scenes([scene(overlay="world_selector", selected=3),
                            scene(overlay="network_retry"), scene("world"),
                            scene(overlay="world_selector", selected=1, worlds=(1, 2))]))
        self.assertNotIn("已成功返回", self.output.getvalue())

    def test_last_allowed_network_retry_can_succeed(self):
        states = [scene(overlay="network_retry")] * DuelUtils.WORLD_CHANGE_NETWORK_MAX_ATTEMPTS
        states += [scene(overlay="world_selector", selected=3), scene("world")]
        self.assertTrue(self.run_scenes(states))
        self.assertEqual(self.click.call_count, 16)

    def test_loading_after_target_click_does_not_authorize_more_input(self):
        self.assertTrue(self.run_scenes([scene(overlay="world_selector", selected=1),
                            scene(), scene(), scene("world"),
                            scene(overlay="world_selector", selected=3), scene("world")]))
        self.assertEqual(self.click.call_args_list, [mock.call(TARGET), mock.call(OPENER), mock.call(OPENER)])

    def test_failed_target_input_returns_failure_without_esc(self):
        self.click.return_value = False
        self.assertFalse(self.run_scenes([scene(overlay="world_selector", selected=1)]))
        self.esc.assert_not_called()
        self.assertNotIn("已成功返回", self.output.getvalue())

    def test_missing_retry_control_never_clicks_background_world(self):
        state = scene(overlay="network_retry", selected=3)
        state.page.overlay_action = None
        self.assertFalse(self.run_scenes([state]))
        self.click.assert_not_called()
        self.esc.assert_not_called()

    def test_failed_capture_and_failed_input_stop(self):
        self.read.side_effect = RuntimeError("capture")
        self.assertFalse(DuelUtils.change_world(3))
        self.click.assert_not_called()
        self.click.return_value = False
        self.assertFalse(self.run_scenes([scene("world")]))
        self.click.return_value = False
        self.assertFalse(self.run_scenes([scene(overlay="world_selector", selected=3)]))

    def test_cancellation_is_not_swallowed(self):
        self.read.side_effect = TaskCancelled()
        with self.assertRaises(TaskCancelled):
            DuelUtils.change_world(3)
        self.click.assert_not_called()

    def test_invalid_world_does_not_capture(self):
        for value in (0, 10, "3", True, None):
            self.assertFalse(DuelUtils.change_world(value))
        self.read.assert_not_called()


class PasserReturnGuardTest(unittest.TestCase):
    def make_bot(self):
        bot = object.__new__(PasserDuelV2)
        bot.config = NS(if_special_event_duel=False, use_duel_orb=False,
                        passer_duel_return_world_idx=3,
                        yugioh_auto_duel_feishu_webhook_url="https://example.test/hook")
        bot.runtime_context = NS(duel_success_flag=True, special_event_file_name=None)
        bot._ensure_map_page = mock.Mock()
        bot._dismiss_appearance_popup = mock.Mock()
        bot.get_passer_loc = mock.Mock(return_value=None)
        bot.get_exclamation_mark_loc = mock.Mock(return_value=None)
        bot._record_run_result = mock.Mock()
        return bot

    @mock.patch("duel_module.PasserDuelV2.send_feishu_alert", return_value=True)
    def test_nontrue_return_alerts_once_and_does_not_mark_task_failed(self, alert):
        bot = self.make_bot()
        for result in (False, None, 1):
            with self.subTest(result=result), mock.patch.object(DuelUtils, "change_world", return_value=result):
                alert.reset_mock()
                with redirect_stdout(io.StringIO()):
                    self.assertFalse(bot._return_to_world(3, "全部路人清理结束"))
                self.assertTrue(bot.runtime_context.duel_success_flag)
                alert.assert_called_once()
                self.assertIn("3（GX）", alert.call_args.args[0])
                self.assertIn("全部路人清理结束", alert.call_args.args[0])
                self.assertIn("继续当前任务", alert.call_args.args[0])

    @mock.patch("duel_module.PasserDuelV2.send_feishu_alert")
    def test_successful_return_does_not_alert(self, alert):
        bot = self.make_bot()
        with mock.patch.object(DuelUtils, "change_world", return_value=True):
            self.assertTrue(bot._return_to_world(3, "全部路人清理结束"))
        alert.assert_not_called()

    @mock.patch("duel_module.PasserDuelV2.send_feishu_alert", return_value=False)
    def test_run_continues_keys_after_failed_return_and_failed_alert(self, alert):
        bot = self.make_bot()
        output = io.StringIO()
        with mock.patch.object(DuelUtils, "change_world", return_value=False), \
                mock.patch.object(DuelUtils, "get_world_change_loc", return_value=None), \
                mock.patch.object(DuelUtils.CommonUtils, "click_retry"), \
                mock.patch.object(DuelUtils.ClickUtils, "click_by_img", return_value=True), \
                mock.patch("duel_module.PasserDuelV2.task_sleep"), redirect_stdout(output):
            bot.run()
        self.assertEqual(bot.get_exclamation_mark_loc.call_count, 5)
        bot._record_run_result.assert_called_once_with(0, 0)
        self.assertIn("返回指定世界未成功", output.getvalue())
        self.assertIn("准备捡钥匙任务", output.getvalue())
        self.assertNotIn("所有世界路人清理完毕，已返回指定世界", output.getvalue())
        self.assertTrue(bot.runtime_context.duel_success_flag)
        alert.assert_called_once()
        self.assertEqual(bot._ensure_map_page.call_args_list,
                         [mock.call("world"), mock.call("world"), mock.call("world"),
                          mock.call("home"), mock.call("world")])

    @mock.patch("duel_module.PasserDuelV2.send_feishu_alert", side_effect=OSError("network"))
    def test_unexpected_alert_exception_is_best_effort(self, alert):
        bot = self.make_bot()
        with mock.patch.object(DuelUtils, "change_world", return_value=False), redirect_stdout(io.StringIO()):
            self.assertFalse(bot._return_to_world(3, "特殊事件结束"))
        self.assertTrue(bot.runtime_context.duel_success_flag)

    @mock.patch("duel_module.PasserDuelV2.send_feishu_alert", return_value=True)
    def test_special_event_return_failure_continues_both_passer_loops(self, alert):
        for first_loop in (True, False):
            with self.subTest(first_loop=first_loop):
                alert.reset_mock()
                bot = self.make_bot()
                bot.config.if_special_event_duel = True
                bot.config.special_event_duel_return_world_idx = 3
                bot.eventDispatcherService = NS(dispatchEvent=mock.Mock())
                events = iter(["event", None] if first_loop else [None, "event"])
                def refresh():
                    bot.runtime_context.special_event_file_name = next(events, None)
                bot._refresh_special_event = refresh
                with mock.patch.object(DuelUtils, "change_world", side_effect=[False, True]), \
                        mock.patch.object(DuelUtils, "get_world_change_loc", return_value=None), \
                        mock.patch.object(DuelUtils.CommonUtils, "click_retry"), \
                        mock.patch.object(DuelUtils.ClickUtils, "click_by_img", return_value=True), \
                        mock.patch("duel_module.PasserDuelV2.task_sleep"), redirect_stdout(io.StringIO()):
                    bot.run()
                bot.eventDispatcherService.dispatchEvent.assert_called_once()
                self.assertEqual(bot.get_exclamation_mark_loc.call_count, 5)
                self.assertTrue(bot.runtime_context.duel_success_flag)
                alert.assert_called_once()
                self.assertIn("特殊事件结束", alert.call_args.args[0])

    @mock.patch("duel_module.PasserDuelV2.send_feishu_alert", return_value=True)
    def test_genuine_map_recovery_failure_still_raises(self, alert):
        bot = self.make_bot()
        bot._ensure_map_page.side_effect = [None, None, MapPageError("map unavailable")]
        with mock.patch.object(DuelUtils, "change_world", return_value=False), \
                mock.patch.object(DuelUtils, "get_world_change_loc", return_value=None), \
                mock.patch.object(DuelUtils.CommonUtils, "click_retry"), redirect_stdout(io.StringIO()):
            with self.assertRaises(MapPageError):
                bot.run()
        bot.get_exclamation_mark_loc.assert_not_called()
        alert.assert_called_once()


if __name__ == "__main__":
    unittest.main()
