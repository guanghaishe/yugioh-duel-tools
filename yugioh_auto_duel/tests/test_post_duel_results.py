import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from constant import CommonConstants  # noqa: E402
from duel_module.BaseDuel import BaseDuel  # noqa: E402
from util import DuelUtils  # noqa: E402


class PostDuelResultsTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        self.duel = BaseDuel(SimpleNamespace(if_special_event_duel=False), self.context)
        self.state = "participants"
        self.next_loc = SimpleNamespace(x=460, y=1265)
        self.hao_loc = SimpleNamespace(x=460, y=980)
        self.actions = []
        self.locate = mock.patch(
            "duel_module.BaseDuel.ClickUtils.get_img_location", side_effect=self.locate_image
        ).start()
        self.hao = mock.patch(
            "duel_module.BaseDuel.DuelUtils.get_hao_loc",
            side_effect=lambda **kwargs: self.hao_loc if self.state == "points" else None,
        ).start()
        self.click = mock.patch(
            "duel_module.BaseDuel.ClickUtils.click_by_location", side_effect=self.advance
        ).start()
        self.click_image = mock.patch(
            "duel_module.BaseDuel.ClickUtils.click_by_img", side_effect=self.click_background
        ).start()
        mock.patch.object(self.duel, "_dismiss_appearance_popup").start()
        mock.patch("duel_module.BaseDuel.task_sleep").start()
        mock.patch("duel_module.BaseDuel.CommonUtils.click_retry").start()
        # The original reward loop has already ended; these results arrive later.
        mock.patch("duel_module.BaseDuel.DuelUtils.if_exist_reward", return_value=False).start()
        mock.patch("duel_module.BaseDuel.DuelUtils.if_exist_end_reward", return_value=True).start()
        self.addCleanup(mock.patch.stopall)

    def locate_image(self, image, **kwargs):
        if image == CommonConstants.next_step_img and self.state in ("participants", "chests"):
            self.assertTrue(kwargs.get("raise_on_error"))
            return self.next_loc
        if image == CommonConstants.dialog_mark_img and self.state == "dialog":
            return object()
        # The underlying event's back button may match through the overlay.
        if image == CommonConstants.back_img and self.state != "world":
            return object()
        return None

    def advance(self, location):
        expected = self.hao_loc if self.state == "points" else self.next_loc
        self.assertIs(location, expected)
        self.actions.append(self.state)
        self.state = {"participants": "chests", "chests": "points", "points": "event"}[self.state]
        return True

    def click_background(self, image):
        if image == CommonConstants.dialog_mark_img:
            self.actions.append("dialog")
            self.state = "participants"
            return True
        if image == CommonConstants.back_img:
            self.assertEqual(self.state, "event", "不得点击结算弹窗底层的后退")
            self.actions.append("back")
            self.state = "world"
            return True
        return False

    def test_late_results_complete_before_background_back(self):
        self.duel.after_duel()
        self.assertEqual(self.actions, ["participants", "chests", "points", "back"])
        self.assertEqual(self.state, "world")
        self.assertTrue(self.context.duel_success_flag)

    def test_results_can_appear_after_the_last_dialog(self):
        self.state = "dialog"
        self.duel.after_duel()
        self.assertEqual(self.actions, ["dialog", "participants", "chests", "points", "back"])

    def test_results_take_priority_over_background_ready_page(self):
        with mock.patch.object(self.duel, "_keep_post_duel_page", return_value=True):
            self.duel.after_duel()
        self.assertEqual(self.actions, ["participants", "chests", "points"])
        self.click_image.assert_not_called()

    def test_results_appearing_during_exit_wait_are_cleared_first(self):
        self.state = "event"

        def during_wait(seconds):
            if seconds == 3:
                self.state = "participants"

        with mock.patch("duel_module.BaseDuel.task_sleep", side_effect=during_wait):
            self.duel.after_duel()
        self.assertEqual(self.actions, ["participants", "chests", "points", "back"])

    def test_stuck_next_button_stops_after_ten_clicks(self):
        self.click.side_effect = None
        self.click.return_value = True
        with self.assertRaisesRegex(RuntimeError, "10 次"):
            self.duel.after_duel()
        self.assertEqual(self.click.call_count, 10)
        self.assertFalse(self.context.duel_success_flag)
        self.click_image.assert_not_called()

    def test_last_allowed_click_is_verified_before_failure(self):
        def last_click(location):
            if self.click.call_count == 10:
                self.state = "world"
            return True

        self.click.side_effect = last_click
        self.duel.after_duel()
        self.assertEqual(self.click.call_count, 10)
        self.assertTrue(self.context.duel_success_flag)

    def test_failed_click_stops_before_background_actions(self):
        self.click.side_effect = None
        self.click.return_value = False
        with self.assertRaisesRegex(RuntimeError, "点击失败"):
            self.duel.after_duel()
        self.assertFalse(self.context.duel_success_flag)
        self.click_image.assert_not_called()

    def test_detection_failure_is_not_absence(self):
        for failing_detector in (self.locate, self.hao):
            with self.subTest(detector=failing_detector):
                self.state = "points"
                self.context.duel_success_flag = True
                original_side_effect = failing_detector.side_effect
                failing_detector.side_effect = OSError("capture failed")
                with self.assertRaisesRegex(RuntimeError, "识别异常"):
                    self.duel.after_duel()
                self.assertFalse(self.context.duel_success_flag)
                self.click.assert_not_called()
                self.click_image.assert_not_called()
                failing_detector.side_effect = original_side_effect

    def test_absent_results_do_not_click(self):
        self.state = "world"
        self.duel.after_duel()
        self.click.assert_not_called()
        self.click_image.assert_not_called()


class HaoDetectionTest(unittest.TestCase):
    def test_strict_lookup_propagates_errors(self):
        with mock.patch.object(DuelUtils, "hao_logo_list", ["01.png"]), mock.patch(
            "util.DuelUtils.ClickUtils.get_img_location", side_effect=OSError("capture failed")
        ) as locate:
            with self.assertRaises(OSError):
                DuelUtils.get_hao_loc(raise_on_error=True)
            locate.assert_called_once_with(CommonConstants.hao_logo_dir + "01.png", raise_on_error=True)

    def test_returns_the_observed_location_without_a_second_capture(self):
        location = object()
        with mock.patch.object(DuelUtils, "hao_logo_list", ["01.png"]), mock.patch(
            "util.DuelUtils.ClickUtils.get_img_location", return_value=location
        ) as locate:
            self.assertIs(DuelUtils.get_hao_loc(), location)
            locate.assert_called_once_with(CommonConstants.hao_logo_dir + "01.png")


if __name__ == "__main__":
    unittest.main()
