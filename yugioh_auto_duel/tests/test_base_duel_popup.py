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

from constant import CommonConstants, SpecialEventConstants  # noqa: E402
from duel_module.BaseDuel import AppearancePopupError, BaseDuel  # noqa: E402
from gui.YugiohGUI import YugiohGUI  # noqa: E402
from util import ClickUtils  # noqa: E402
from util.MapPageDetector import MapPageObservation  # noqa: E402


class BaseDuelPopupTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        self.duel = BaseDuel(SimpleNamespace(if_special_event_duel=False), self.context)
        self.close_loc = SimpleNamespace(x=290, y=440)
        self.activity_loc = SimpleNamespace(x=435, y=440)
        self.activity_image = SpecialEventConstants.goto_activity_img
        self.visible = True
        self.actions = []
        self.sleep = mock.patch("duel_module.BaseDuel.task_sleep").start()
        self.locate = mock.patch(
            "duel_module.BaseDuel.ClickUtils.get_img_location",
            side_effect=self.locate_image,
        ).start()
        self.click = mock.patch(
            "duel_module.BaseDuel.ClickUtils.click_by_location",
            side_effect=self.click_location,
        ).start()
        self.click_image = mock.patch(
            "duel_module.BaseDuel.ClickUtils.click_by_img",
            side_effect=self.click_dialog,
        ).start()
        mock.patch("duel_module.BaseDuel.CommonUtils.click_retry").start()
        mock.patch(
            "duel_module.BaseDuel.MapPageDetector.read_map_page",
            return_value=MapPageObservation(mode="world"),
        ).start()
        self.addCleanup(mock.patch.stopall)

    def locate_image(self, image, **kwargs):
        if image == self.activity_image:
            return self.activity_loc if self.visible else None
        if image == CommonConstants.close_button_img:
            return self.close_loc
        if image == CommonConstants.dialog_mark_img:
            # 背景对话与弹窗同时被识别，必须先关闭弹窗。
            return SimpleNamespace(x=570, y=630)
        return None

    def click_location(self, location):
        self.actions.append(location)
        if location is self.close_loc:
            self.visible = False
        return True

    def click_dialog(self, image):
        self.assertFalse(self.visible, "弹窗未消失时不得点击底层对话")
        self.actions.append(image)
        return True

    def test_close_only_is_not_treated_as_appearance_popup(self):
        self.visible = False
        self.duel._dismiss_appearance_popup()
        self.click.assert_not_called()
        self.assertEqual(
            self.locate.call_args_list,
            [mock.call(SpecialEventConstants.goto_activity_img, raise_on_error=True),
             mock.call(SpecialEventConstants.goto_appearance_location_img, raise_on_error=True)],
        )

    def test_closes_popup_and_verifies_it_disappeared(self):
        self.duel._dismiss_appearance_popup()
        self.assertEqual(self.actions, [self.close_loc])
        self.assertEqual(
            self.locate.call_args_list,
            [
                mock.call(SpecialEventConstants.goto_activity_img, raise_on_error=True),
                mock.call(CommonConstants.close_button_img, raise_on_error=True),
                mock.call(SpecialEventConstants.goto_activity_img, raise_on_error=True),
                mock.call(SpecialEventConstants.goto_appearance_location_img, raise_on_error=True),
            ],
        )

    def test_destination_popup_is_closed_and_reobserved(self):
        self.activity_image = SpecialEventConstants.goto_appearance_location_img
        self.duel._dismiss_appearance_popup()
        self.assertEqual(self.actions, [self.close_loc])
        self.assertFalse(self.visible)
        self.assertTrue(self.context.duel_success_flag)

    def test_destination_popup_during_home_switch_is_closed_before_confirmation(self):
        self.visible = False
        self.activity_image = SpecialEventConstants.goto_appearance_location_img
        toggle = SimpleNamespace(x=600, y=800)
        pages = iter((MapPageObservation(mode="world", toggle=toggle),
                      MapPageObservation(mode="home")))

        def observe():
            self.assertFalse(self.visible, "弹窗未关闭时不得确认 HOME")
            return next(pages)

        def click(location):
            if location is toggle:
                self.visible = True
                self.actions.append(toggle)
                return True
            return self.click_location(location)

        self.click.side_effect = click
        with mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page", side_effect=observe):
            self.duel._ensure_map_page("home")
        self.assertEqual(self.actions, [toggle, self.close_loc])

    def test_destination_popup_has_same_bounded_failure_behavior(self):
        self.activity_image = SpecialEventConstants.goto_appearance_location_img
        self.click.side_effect = None
        self.click.return_value = True
        with self.assertRaisesRegex(AppearancePopupError, "3 次"):
            self.duel._dismiss_appearance_popup()
        self.assertEqual(self.click.call_count, 3)
        self.assertFalse(self.context.duel_success_flag)

    def test_destination_lookup_error_stops_without_background_input(self):
        self.locate.side_effect = [None, OSError("capture failed")]
        with self.assertRaisesRegex(AppearancePopupError, "识别异常"):
            self.duel.before_duel()
        self.click.assert_not_called()
        self.click_image.assert_not_called()
        self.assertFalse(self.context.duel_success_flag)

    def test_popup_still_visible_stops_after_three_clicks(self):
        self.click.side_effect = None
        self.click.return_value = True
        with self.assertRaisesRegex(AppearancePopupError, "3 次"):
            self.duel._dismiss_appearance_popup()
        self.assertEqual(self.click.call_count, 3)
        self.assertFalse(self.context.duel_success_flag)
        self.click_image.assert_not_called()

    def test_popup_can_disappear_after_last_allowed_click(self):
        def close_on_third_click(location):
            if self.click.call_count == 3:
                self.visible = False
            return True

        self.click.side_effect = close_on_third_click
        self.duel._dismiss_appearance_popup()
        self.assertEqual(self.click.call_count, 3)
        self.assertTrue(self.context.duel_success_flag)

    def test_missing_or_misaligned_close_button_does_not_click(self):
        for image in (SpecialEventConstants.goto_activity_img,
                      SpecialEventConstants.goto_appearance_location_img):
            for close_loc in (
                None,
                SimpleNamespace(x=500, y=440),
                SimpleNamespace(x=290, y=520),
            ):
                with self.subTest(image=image, close_loc=close_loc):
                    self.activity_image = image
                    self.close_loc = close_loc
                    with self.assertRaises(AppearancePopupError):
                        self.duel._dismiss_appearance_popup()
        self.click.assert_not_called()

    def test_click_failure_stops_without_clicking_dialog(self):
        self.click.side_effect = None
        self.click.return_value = False
        with self.assertRaisesRegex(AppearancePopupError, "关闭失败"):
            self.duel.before_duel()
        self.click.assert_called_once_with(self.close_loc)
        self.click_image.assert_not_called()
        self.assertFalse(self.context.duel_success_flag)

    def test_detector_failure_does_not_mean_popup_is_absent(self):
        for during_verification in (False, True):
            with self.subTest(during_verification=during_verification):
                self.visible = True
                self.context.duel_success_flag = True
                self.click.reset_mock()
                self.locate.side_effect = (
                    [self.activity_loc, self.close_loc, OSError("capture failed")]
                    if during_verification else OSError("capture failed")
                )
                with self.assertRaisesRegex(AppearancePopupError, "识别异常"):
                    self.duel.before_duel()
                self.assertEqual(self.click.call_count, int(during_verification))
                self.click_image.assert_not_called()
                self.assertFalse(self.context.duel_success_flag)

    @mock.patch("duel_module.BaseDuel.DuelUtils.get_all_duel_logo_locs")
    @mock.patch("duel_module.BaseDuel.DuelUtils.get_duel_logo_loc")
    def test_before_duel_closes_popup_before_background_dialog(
        self, duel_logo, all_duel_logos
    ):
        duel_loc = SimpleNamespace(x=400, y=500)
        duel_logo.side_effect = [duel_loc, None]
        all_duel_logos.return_value = [duel_loc]
        original_locate = self.locate.side_effect
        self.locate.side_effect = lambda image, **kwargs: (
            None if image == CommonConstants.dialog_mark_img and self.actions
            and self.actions[-1] is duel_loc else original_locate(image, **kwargs)
        )
        self.duel.before_duel()
        self.assertEqual(
            self.actions, [self.close_loc, CommonConstants.dialog_mark_img, duel_loc]
        )
        self.assertTrue(self.context.duel_success_flag)

    @mock.patch("duel_module.BaseDuel.DuelUtils.if_exist_end_reward", return_value=True)
    @mock.patch("duel_module.BaseDuel.DuelUtils.if_exist_reward", return_value=False)
    def test_after_duel_closes_popup_even_when_dialog_is_hidden(self, *_):
        def locate(image, **kwargs):
            if image == CommonConstants.dialog_mark_img:
                return None
            if image == CommonConstants.close_button_img and not self.visible:
                return None
            return self.locate_image(image, **kwargs)

        self.locate.side_effect = locate
        self.duel.after_duel()
        self.assertEqual(self.actions, [self.close_loc])

    @mock.patch("duel_module.BaseDuel.DuelUtils.if_exist_end_reward", return_value=True)
    @mock.patch("duel_module.BaseDuel.DuelUtils.if_exist_reward", return_value=False)
    def test_after_duel_closes_popup_before_visible_dialog(self, *_):
        dialog_visible = True

        def locate(image, **kwargs):
            if image == CommonConstants.dialog_mark_img:
                return object() if dialog_visible else None
            if image == CommonConstants.close_button_img and not self.visible:
                return None
            return self.locate_image(image, **kwargs)

        def advance_dialog(image):
            nonlocal dialog_visible
            self.click_dialog(image)
            dialog_visible = False

        self.locate.side_effect = locate
        self.click_image.side_effect = advance_dialog
        self.duel.after_duel()
        self.assertEqual(self.actions, [self.close_loc, CommonConstants.dialog_mark_img])

    @mock.patch("duel_module.BaseDuel.DuelUtils.if_exist_reward", return_value=True)
    def test_reward_loop_stops_before_fallback_when_popup_cannot_close(self, *_):
        self.click.side_effect = None
        self.click.return_value = False
        with self.assertRaises(AppearancePopupError):
            self.duel.after_duel()
        self.click.assert_called_once_with(self.close_loc)
        self.click_image.assert_not_called()

    def test_all_workers_clear_home_popup_before_starting(self):
        for task_name in ("路人决斗", "传送门决斗", "救援决斗", "卡片转换"):
            with self.subTest(task_name=task_name):
                self.visible = True
                gui = YugiohGUI.__new__(YugiohGUI)
                gui.config = self.duel.config
                gui.runtime_context = self.context
                gui.stop_flag = False
                gui.stop_event = threading.Event()

                def worker(name, count):
                    self.assertFalse(self.visible)
                    self.assertEqual((name, count), (task_name, 1))

                target = mock.Mock(side_effect=worker)
                gui._run_worker(target, task_name, 1)
                target.assert_called_once_with(task_name, 1)
                self.assertFalse(gui.stop_flag)

    def test_startup_failure_prevents_worker_from_running(self):
        gui = YugiohGUI.__new__(YugiohGUI)
        gui.config = self.duel.config
        gui.runtime_context = self.context
        gui.stop_flag = False
        gui.stop_event = threading.Event()
        self.click.side_effect = None
        self.click.return_value = True
        worker = mock.Mock()
        gui._run_worker(worker, "路人决斗", 1000)
        worker.assert_not_called()
        self.assertEqual(self.click.call_count, 3)
        self.assertTrue(gui.stop_flag)
        self.assertTrue(gui.stop_event.is_set())

    def test_startup_resets_stale_state_after_popup_is_cleared(self):
        self.context.duel_success_flag = False
        self.context.duel_loc = object()
        self.context.end_duel_loc = object()
        self.context.special_event_file_name = "goto_activity.png"
        self.duel.prepare_task()
        self.assertFalse(self.visible)
        self.assertTrue(self.context.duel_success_flag)
        self.assertIsNone(self.context.duel_loc)
        self.assertIsNone(self.context.end_duel_loc)
        self.assertIsNone(self.context.special_event_file_name)


class PopupFailureBoundaryTest(unittest.TestCase):
    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    @mock.patch("gui.YugiohGUI.BaseDuel.prepare_task")
    def test_unexpected_worker_error_is_visible_and_restores_sleep(self, prepare_task, send_alert):
        gui = YugiohGUI.__new__(YugiohGUI)
        gui.config = SimpleNamespace()
        gui.runtime_context = SimpleNamespace()
        gui.stop_flag = False
        gui.stop_event = threading.Event()
        worker = mock.Mock(side_effect=ValueError("needle dimension(s) exceed the haystack image"))
        original_sleep = time.sleep
        with mock.patch("builtins.print") as output:
            gui._run_worker(worker, "传送门决斗", 1)
        output.assert_called_once()
        self.assertIn("ValueError", output.call_args.args[0])
        self.assertIn("needle dimension", output.call_args.args[0])
        send_alert.assert_called_once()
        self.assertTrue(gui.stop_flag)
        self.assertTrue(gui.stop_event.is_set())
        self.assertIs(time.sleep, original_sleep)

    @mock.patch("gui.YugiohGUI.BaseDuel.prepare_task")
    def test_gui_stops_worker_and_restores_sleep_after_popup_failure(self, prepare_task):
        gui = YugiohGUI.__new__(YugiohGUI)
        gui.config = SimpleNamespace()
        gui.runtime_context = SimpleNamespace()
        gui.stop_flag = False
        gui.stop_event = threading.Event()
        worker = mock.Mock(side_effect=AppearancePopupError("弹窗未消失"))
        original_sleep = time.sleep
        gui._run_worker(worker, "路人决斗", 1000)
        self.assertTrue(gui.stop_flag)
        self.assertTrue(gui.stop_event.is_set())
        self.assertIs(time.sleep, original_sleep)
        worker.assert_called_once_with("路人决斗", 1000)
        prepare_task.assert_called_once_with()

    def test_strict_detection_propagates_capture_error(self):
        class ImageNotFound(Exception):
            pass

        with mock.patch.object(ClickUtils.pyautogui, "ImageNotFoundException", ImageNotFound), \
                mock.patch.object(
                    ClickUtils.pyautogui, "locateCenterOnScreen", side_effect=OSError("capture failed")
                ):
            with self.assertRaises(OSError):
                ClickUtils.get_img_location("popup.png", raise_on_error=True)
            self.assertIsNone(ClickUtils.get_img_location("popup.png"))

    def test_strict_detection_still_returns_none_for_confirmed_absence(self):
        class ImageNotFound(Exception):
            pass

        with mock.patch.object(ClickUtils.pyautogui, "ImageNotFoundException", ImageNotFound), \
                mock.patch.object(
                    ClickUtils.pyautogui, "locateCenterOnScreen", side_effect=ImageNotFound()
                ):
            self.assertIsNone(ClickUtils.get_img_location("popup.png", raise_on_error=True))


if __name__ == "__main__":
    unittest.main()
