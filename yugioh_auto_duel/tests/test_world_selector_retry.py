"""A network error during menu opening must recover before scanning candidates."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from duel_module.BaseDuel import MapPageError  # noqa: E402
from duel_module.PasserDuelV2 import PasserDuelV2  # noqa: E402
from util.MapPageDetector import MapPageObservation, ScreenPoint  # noqa: E402
from util.TaskControl import TaskCancelled  # noqa: E402


class WorldSelectorRetryTest(unittest.TestCase):
    def setUp(self):
        self.bot = PasserDuelV2.__new__(PasserDuelV2)
        self.bot.runtime_context = SimpleNamespace(duel_success_flag=True)
        self.bot._dismiss_appearance_popup = mock.Mock()
        self.candidate = ScreenPoint(700, 500)
        self.bot._find_passer_loc = mock.Mock(return_value=self.candidate)
        self.retry_point = ScreenPoint(650, 640)
        self.retry = MapPageObservation(overlay="network_retry", overlay_action=self.retry_point)
        self.selector = MapPageObservation(overlay="world_selector")
        self.world = MapPageObservation(mode="world")
        self.menu_point = ScreenPoint(350, 480)
        self.read = self.enterContext(mock.patch(
            "duel_module.PasserDuelV2.MapPageDetector.read_map_page"))
        self.click = self.enterContext(mock.patch(
            "duel_module.PasserDuelV2.ClickUtils.click_by_location", return_value=True))
        self.menu = self.enterContext(mock.patch(
            "duel_module.PasserDuelV2.DuelUtils.get_world_change_loc", return_value=self.menu_point))
        self.sleep = self.enterContext(mock.patch("duel_module.PasserDuelV2.task_sleep"))

    def test_retry_restores_selector_without_toggling_it_closed(self):
        self.read.side_effect = [self.retry, self.selector]
        self.assertEqual(self.bot._find_passer_in_world_selector(), self.candidate)
        self.click.assert_called_once_with(self.retry_point)
        self.menu.assert_not_called()
        self.bot._find_passer_loc.assert_called_once_with(())

    def test_retry_world_reopens_fresh_menu_before_scanning(self):
        self.read.side_effect = [self.retry, MapPageObservation(), self.world, self.selector]
        self.assertEqual(self.bot._find_passer_in_world_selector(), self.candidate)
        self.assertEqual(self.click.call_args_list,
                         [mock.call(self.retry_point), mock.call(self.menu_point)])
        self.menu.assert_called_once_with()

    def test_final_observation_retry_refreshes_budget_and_fifteenth_retry_can_reopen(self):
        unknowns = [MapPageObservation()] * self.bot.WORLD_SELECTOR_MAX_ATTEMPTS
        self.read.side_effect = (unknowns + [self.retry]) * 15 + [self.world] + unknowns + [self.selector]
        self.assertEqual(self.bot._find_passer_in_world_selector(), self.candidate)
        self.assertEqual(self.click.call_args_list,
                         [mock.call(self.retry_point)] * 15 + [mock.call(self.menu_point)])

    def test_sixteenth_retry_stops_without_candidate_scan(self):
        self.read.side_effect = [self.retry, self.world] * 16
        with self.assertRaises(MapPageError):
            self.bot._find_passer_in_world_selector()
        self.assertEqual(self.click.call_args_list,
                         [mock.call(self.retry_point), mock.call(self.menu_point)] * 15)
        self.bot._find_passer_loc.assert_not_called()
        self.assertFalse(self.bot.runtime_context.duel_success_flag)

    def test_unknown_after_retry_never_reopens_or_scans(self):
        self.read.side_effect = [self.retry] + [MapPageObservation()] * 10
        with self.assertRaises(MapPageError):
            self.bot._find_passer_in_world_selector()
        self.click.assert_called_once_with(self.retry_point)
        self.menu.assert_not_called()
        self.bot._find_passer_loc.assert_not_called()

    def test_reopened_menu_that_stays_world_is_not_reopened_indefinitely(self):
        self.read.side_effect = [self.retry] + [self.world] * 10
        with self.assertRaises(MapPageError):
            self.bot._find_passer_in_world_selector()
        self.assertEqual(self.click.call_args_list,
                         [mock.call(self.retry_point), mock.call(self.menu_point)])
        self.menu.assert_called_once_with()
        self.bot._find_passer_loc.assert_not_called()

    def test_other_page_after_retry_does_not_authorize_menu_input(self):
        self.read.side_effect = [self.retry] + [MapPageObservation(mode="home")] * 10
        with self.assertRaises(MapPageError):
            self.bot._find_passer_in_world_selector()
        self.click.assert_called_once_with(self.retry_point)
        self.menu.assert_not_called()
        self.bot._find_passer_loc.assert_not_called()

    def test_unchanged_world_without_retry_never_reopens(self):
        self.read.return_value = self.world
        with self.assertRaises(MapPageError):
            self.bot._find_passer_in_world_selector()
        self.click.assert_not_called()
        self.menu.assert_not_called()
        self.bot._find_passer_loc.assert_not_called()

    def test_missing_retry_action_or_failed_retry_input_stops(self):
        for action, click_ok in ((None, True), (self.retry_point, False)):
            with self.subTest(action=action, click_ok=click_ok):
                self.bot.runtime_context.duel_success_flag = True
                self.read.return_value = MapPageObservation(overlay="network_retry", overlay_action=action)
                self.click.reset_mock()
                self.click.return_value = click_ok
                with self.assertRaisesRegex(MapPageError, "网络重试按钮点击失败"):
                    self.bot._find_passer_in_world_selector()
                self.assertEqual(self.click.call_count, int(action is not None))
                self.assertFalse(self.bot.runtime_context.duel_success_flag)
        self.bot._find_passer_loc.assert_not_called()

    def test_missing_or_failed_fresh_menu_control_stops(self):
        for location, click_ok in ((None, True), (self.menu_point, False)):
            with self.subTest(location=location, click_ok=click_ok):
                self.bot.runtime_context.duel_success_flag = True
                self.read.side_effect = [self.retry, self.world]
                self.menu.return_value = location
                self.click.reset_mock()
                self.click.side_effect = [True, click_ok]
                with self.assertRaises(MapPageError):
                    self.bot._find_passer_in_world_selector()
                self.assertEqual(self.click.call_count, 1 + int(location is not None))
                self.assertFalse(self.bot.runtime_context.duel_success_flag)
        self.bot._find_passer_loc.assert_not_called()

    def test_capture_failure_after_retry_stops_without_reopening(self):
        self.read.side_effect = [self.retry, OSError("capture failed")]
        with self.assertRaisesRegex(MapPageError, "世界选择菜单识别异常"):
            self.bot._find_passer_in_world_selector()
        self.click.assert_called_once_with(self.retry_point)
        self.menu.assert_not_called()
        self.bot._find_passer_loc.assert_not_called()
        self.assertFalse(self.bot.runtime_context.duel_success_flag)

    def test_fresh_menu_detection_error_stops_before_menu_input(self):
        self.read.side_effect = [self.retry, self.world]
        self.menu.side_effect = OSError("capture failed")
        with self.assertRaisesRegex(MapPageError, "世界选择菜单入口识别异常"):
            self.bot._find_passer_in_world_selector()
        self.click.assert_called_once_with(self.retry_point)
        self.bot._find_passer_loc.assert_not_called()
        self.assertFalse(self.bot.runtime_context.duel_success_flag)

    def test_cancel_during_reconnect_wait_propagates_without_scanning(self):
        self.read.return_value = self.retry
        self.sleep.side_effect = TaskCancelled()
        with self.assertRaises(TaskCancelled):
            self.bot._find_passer_in_world_selector()
        self.click.assert_called_once_with(self.retry_point)
        self.bot._find_passer_loc.assert_not_called()


if __name__ == "__main__":
    unittest.main()
