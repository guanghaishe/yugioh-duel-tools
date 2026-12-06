import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from constant import CommonConstants  # noqa: E402
from duel_module.BaseDuel import BaseDuel, MapPageError  # noqa: E402
from gui.YugiohGUI import YugiohGUI  # noqa: E402
from util.MapPageDetector import MapPageObservation, ScreenPoint  # noqa: E402


class MapPageTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True)
        self.duel = BaseDuel(None, self.context)
        self.page = "world"
        self.toggle_point = ScreenPoint(300, 570)
        self.actions = []
        self.popup_visible = False
        self.dismiss = mock.patch.object(
            BaseDuel, "_dismiss_appearance_popup", side_effect=self.dismiss_popup
        ).start()
        self.locate = mock.patch(
            "duel_module.BaseDuel.MapPageDetector.read_map_page", side_effect=self.observe_page
        ).start()
        self.click = mock.patch(
            "duel_module.BaseDuel.ClickUtils.click_by_location", side_effect=self.switch_map
        ).start()
        self.click_image = mock.patch(
            "duel_module.BaseDuel.ClickUtils.click_by_img"
        ).start()
        self.press_key = mock.patch(
            "duel_module.BaseDuel.ClickUtils.press_key", return_value=True
        ).start()
        mock.patch("duel_module.BaseDuel.task_sleep").start()
        self.addCleanup(mock.patch.stopall)

    def dismiss_popup(self):
        self.popup_visible = False

    def observe_page(self):
        self.assertFalse(self.popup_visible, "弹窗未处理时不能判断地图页面")
        return MapPageObservation(mode=self.page, toggle=self.toggle_point)

    def switch_map(self, point):
        self.assertEqual(point, self.toggle_point)
        self.page = "home" if self.page == "world" else "world"
        self.actions.append(self.page)
        return True

    def test_switches_world_to_home_after_popup_interruption(self):
        self.popup_visible = True
        self.duel._ensure_map_page("home")
        self.assertEqual(self.page, "home")
        self.assertEqual(self.actions, ["home"])
        self.assertGreaterEqual(self.dismiss.call_count, 2)

    def test_already_on_home_does_not_toggle_to_world(self):
        self.page = "home"
        self.duel._ensure_map_page("home")
        self.click.assert_not_called()
        self.click_image.assert_not_called()

    def test_normal_world_startup_does_not_open_world_selector_or_toggle(self):
        self.page = "world"
        self.duel.prepare_task()
        self.duel._ensure_map_page("world")
        self.click.assert_not_called()
        self.click_image.assert_not_called()
        self.assertTrue(self.context.duel_success_flag)

    def test_already_on_world_does_not_toggle_to_home(self):
        self.duel._ensure_map_page("world")
        self.click.assert_not_called()
        self.click_image.assert_not_called()

    def test_deck_review_is_cancelled_before_target_map_is_accepted(self):
        cancel = ScreenPoint(290, 610)
        popup = MapPageObservation(mode="world", overlay="deck_review", overlay_action=cancel)
        self.locate.side_effect = [popup, MapPageObservation(mode="world")]
        self.click.side_effect = None
        self.click.return_value = True
        self.duel._ensure_map_page("world")
        self.click.assert_called_once_with(cancel)
        self.assertEqual(self.locate.call_count, 2)

    def test_startup_recovers_deck_review_before_resetting_old_failure(self):
        self.context.duel_success_flag = False
        cancel = ScreenPoint(290, 610)
        popup = MapPageObservation(overlay="deck_review", overlay_action=cancel)
        self.locate.side_effect = [popup, popup, MapPageObservation(mode="world")]
        self.click.side_effect = None
        self.click.return_value = True
        self.duel.prepare_task()
        self.click.assert_called_once_with(cancel)
        self.assertTrue(self.context.duel_success_flag)

    def test_deck_review_persistent_or_missing_cancel_never_clicks_background(self):
        for action in (None, ScreenPoint(290, 610)):
            with self.subTest(action=action):
                self.locate.side_effect = None
                self.locate.return_value = MapPageObservation(
                    mode="home", toggle=self.toggle_point,
                    overlay="deck_review", overlay_action=action,
                )
                self.click.reset_mock()
                self.click.side_effect = None
                self.click.return_value = True
                with self.assertRaises(MapPageError):
                    self.duel._ensure_map_page("world")
                self.assertEqual(self.click.call_args_list, [] if action is None else [mock.call(action)] * 3)
                self.assertFalse(self.context.duel_success_flag)
        self.press_key.assert_not_called()

    def test_deck_review_failed_cancel_or_recapture_stops(self):
        popup = MapPageObservation(overlay="deck_review", overlay_action=ScreenPoint(290, 610))
        self.locate.side_effect = [popup]
        self.click.side_effect = None
        self.click.return_value = False
        with self.assertRaisesRegex(MapPageError, "取消失败"):
            self.duel._ensure_map_page("world")
        self.locate.side_effect = [popup, OSError("capture failed")]
        self.click.return_value = True
        with self.assertRaisesRegex(MapPageError, "识别异常"):
            self.duel._ensure_map_page("world")
        self.assertFalse(self.context.duel_success_flag)

    def test_network_retry_is_cleared_before_switching_to_home(self):
        retry = ScreenPoint(650, 640)
        self.locate.side_effect = [
            MapPageObservation(overlay="network_retry", overlay_action=retry),
            MapPageObservation(mode="world", toggle=self.toggle_point),
            MapPageObservation(mode="home"),
        ]
        self.click.side_effect = None
        self.click.return_value = True
        self.duel._ensure_map_page("home")
        self.assertEqual(self.click.call_args_list, [mock.call(retry), mock.call(self.toggle_point)])
        self.assertTrue(self.context.duel_success_flag)
        self.press_key.assert_not_called()

    def test_startup_recovers_network_retry_then_confirms_world(self):
        retry = MapPageObservation(overlay="network_retry", overlay_action=ScreenPoint(650, 640))
        self.locate.side_effect = [retry, retry, MapPageObservation(mode="world")]
        self.click.side_effect = None
        self.click.return_value = True
        self.duel.prepare_task()
        self.click.assert_called_once_with(retry.overlay_action)
        self.assertTrue(self.context.duel_success_flag)

    def test_retry_restores_exhausted_map_budget_before_switching(self):
        retry = ScreenPoint(650, 640)
        retry_frame = MapPageObservation(overlay="network_retry", overlay_action=retry)
        for retry_count in (1, 3, 15):
            for target, current in (("home", "world"), ("world", "home")):
                with self.subTest(retries=retry_count, target=target):
                    self.context.duel_success_flag = True
                    self.locate.side_effect = (
                        ([MapPageObservation()] * 3 + [retry_frame]) * retry_count
                        + [MapPageObservation(mode=current, toggle=self.toggle_point),
                           MapPageObservation(mode=target)]
                    )
                    self.click.reset_mock()
                    self.click.side_effect = None
                    self.click.return_value = True

                    self.duel._ensure_map_page(target)

                    self.assertEqual(
                        self.click.call_args_list,
                        [mock.call(retry)] * retry_count + [mock.call(self.toggle_point)],
                    )
                    self.assertTrue(self.context.duel_success_flag)
        self.press_key.assert_not_called()

    def test_map_budget_refresh_does_not_reset_network_retry_limit(self):
        retry = ScreenPoint(650, 640)
        retry_frame = MapPageObservation(overlay="network_retry", overlay_action=retry)
        self.locate.side_effect = ([MapPageObservation()] * 3 + [retry_frame]) * 16
        self.click.side_effect = None
        self.click.return_value = True

        with self.assertRaisesRegex(MapPageError, "网络重试弹窗"):
            self.duel._ensure_map_page("home")

        self.assertEqual(self.click.call_args_list, [mock.call(retry)] * 15)
        self.assertEqual(self.locate.call_count, 64)
        self.assertFalse(self.context.duel_success_flag)

    def test_unknown_map_after_retry_still_has_bounded_waits(self):
        retry = ScreenPoint(650, 640)
        self.locate.side_effect = (
            [MapPageObservation()] * 3
            + [MapPageObservation(overlay="network_retry", overlay_action=retry)]
            + [MapPageObservation()] * 4
        )
        self.click.side_effect = None
        self.click.return_value = True

        with self.assertRaisesRegex(MapPageError, "无法确认已进入 HOME"):
            self.duel._ensure_map_page("home")

        self.click.assert_called_once_with(retry)
        self.assertEqual(self.locate.call_count, 8)
        self.assertFalse(self.context.duel_success_flag)

    def test_unchanged_map_after_retry_still_requires_target_confirmation(self):
        retry = ScreenPoint(650, 640)
        self.locate.side_effect = (
            [MapPageObservation()] * 3
            + [MapPageObservation(overlay="network_retry", overlay_action=retry)]
            + [MapPageObservation(mode="world", toggle=self.toggle_point)] * 4
        )
        self.click.side_effect = None
        self.click.return_value = True

        with self.assertRaisesRegex(MapPageError, "无法确认已进入 HOME"):
            self.duel._ensure_map_page("home")

        self.assertEqual(
            self.click.call_args_list,
            [mock.call(retry)] + [mock.call(self.toggle_point)] * 3,
        )
        self.assertFalse(self.context.duel_success_flag)

    def test_network_retry_has_priority_over_visible_home(self):
        retry = ScreenPoint(650, 640)
        self.locate.side_effect = [
            MapPageObservation(mode="home", overlay="network_retry", overlay_action=retry),
            MapPageObservation(mode="home"),
        ]
        self.click.side_effect = None
        self.click.return_value = True
        self.duel._ensure_map_page("home")
        self.click.assert_called_once_with(retry)
        self.assertEqual(self.locate.call_count, 2)

    def test_persistent_network_retry_is_bounded(self):
        retry = ScreenPoint(650, 640)
        self.locate.side_effect = None
        self.locate.return_value = MapPageObservation(overlay="network_retry", overlay_action=retry)
        self.click.side_effect = None
        self.click.return_value = True
        with self.assertRaisesRegex(MapPageError, "网络重试弹窗"):
            self.duel._ensure_map_page("home")
        self.assertEqual(self.click.call_args_list, [mock.call(retry)] * 15)
        self.assertFalse(self.context.duel_success_flag)

    def test_network_retry_click_failure_or_missing_button_stops(self):
        for action in (None, ScreenPoint(650, 640)):
            with self.subTest(action=action):
                self.locate.side_effect = None
                self.locate.return_value = MapPageObservation(overlay="network_retry", overlay_action=action)
                self.click.side_effect = None
                self.click.return_value = False
                self.click.reset_mock()
                with self.assertRaisesRegex(MapPageError, "网络重试按钮点击失败"):
                    self.duel._ensure_map_page("home")
                self.assertEqual(self.click.call_count, 0 if action is None else 1)
                self.assertFalse(self.context.duel_success_flag)

    def test_capture_failure_after_retry_does_not_confirm_recovery(self):
        self.locate.side_effect = [
            MapPageObservation(overlay="network_retry", overlay_action=ScreenPoint(650, 640)),
            OSError("capture failed"),
        ]
        self.click.side_effect = None
        self.click.return_value = True
        with self.assertRaisesRegex(MapPageError, "识别异常"):
            self.duel._ensure_map_page("home")
        self.assertFalse(self.context.duel_success_flag)

    def test_enter_key_page_once_and_return_world_once(self):
        self.page = "world"
        self.duel._ensure_map_page("home")
        self.duel._ensure_map_page("home")
        self.duel._ensure_map_page("world")
        self.duel._ensure_map_page("world")
        self.assertEqual(self.actions, ["home", "world"])
        self.assertEqual(self.page, "world")

    def test_popup_during_switch_is_cleared_before_verification(self):
        def switch_and_show_popup(*args):
            self.switch_map(*args)
            self.popup_visible = True
            return True

        self.click.side_effect = switch_and_show_popup
        self.duel._ensure_map_page("home")
        self.assertFalse(self.popup_visible)
        self.assertEqual(self.actions, ["home"])
        self.click_image.assert_not_called()

    def test_missing_or_ambiguous_markers_stop_without_clicks(self):
        for result in (MapPageObservation(), MapPageObservation(home_score=0.9, world_score=0.9)):
            with self.subTest(result=result):
                self.locate.side_effect = None
                self.locate.return_value = result
                with self.assertRaisesRegex(MapPageError, "无法确认"):
                    self.duel._ensure_map_page("home")
        self.click.assert_not_called()
        self.press_key.assert_not_called()
        self.assertFalse(self.context.duel_success_flag)

    def test_failed_switch_does_not_count_as_home(self):
        self.click.side_effect = None
        self.click.return_value = False
        with self.assertRaisesRegex(MapPageError, "切换到 HOME 页面失败"):
            self.duel._ensure_map_page("home")
        self.assertEqual(self.page, "world")
        self.assertFalse(self.context.duel_success_flag)

    def test_unchanged_page_has_bounded_retries(self):
        self.click.side_effect = None
        self.click.return_value = True
        with self.assertRaises(MapPageError):
            self.duel._ensure_map_page("home")
        self.assertEqual(self.click.call_count, 3)

    def test_detection_error_after_click_does_not_confirm_home(self):
        self.locate.side_effect = [
            MapPageObservation(mode="world", toggle=self.toggle_point), OSError("capture failed")
        ]
        with self.assertRaisesRegex(MapPageError, "识别异常"):
            self.duel._ensure_map_page("home")
        self.click.assert_called_once_with(self.toggle_point)
        self.assertFalse(self.context.duel_success_flag)

    def test_any_worker_starting_on_key_page_recovers_world_first(self):
        self.page = "home"
        gui = YugiohGUI.__new__(YugiohGUI)
        gui.config = None
        gui.runtime_context = self.context
        gui.stop_event = threading.Event()
        gui.stop_flag = False
        worker = mock.Mock(side_effect=lambda *_: self.assertEqual(self.page, "world"))
        gui._run_worker(worker, "传送门决斗", 1)
        worker.assert_called_once_with("传送门决斗", 1)
        self.assertEqual(self.actions, ["world"])

    def test_startup_map_failure_does_not_start_worker(self):
        self.page = "home"
        gui = YugiohGUI.__new__(YugiohGUI)
        gui.config = None
        gui.runtime_context = self.context
        gui.stop_event = threading.Event()
        gui.stop_flag = False
        self.click.side_effect = None
        self.click.return_value = False
        worker = mock.Mock()
        gui._run_worker(worker, "路人决斗", 1)
        worker.assert_not_called()
        self.assertTrue(gui.stop_event.is_set())
        self.assertTrue(gui.stop_flag)

    def test_leftover_selector_is_closed_before_world_verification(self):
        self.locate.side_effect = [
            MapPageObservation(overlay="world_selector", overlay_score=0.94),
            MapPageObservation(mode="world"),
        ]
        self.duel._ensure_map_page("world")
        self.press_key.assert_called_once_with("esc")
        self.click.assert_not_called()

    def test_startup_recovers_leftover_selector(self):
        selector = MapPageObservation(overlay="world_selector", overlay_score=0.94)
        self.locate.side_effect = [selector, selector, MapPageObservation(mode="world")]
        self.duel.prepare_task()
        self.press_key.assert_called_once_with("esc")
        self.assertTrue(self.context.duel_success_flag)

    def test_selector_dismissal_failure_stops(self):
        self.locate.side_effect = None
        self.locate.return_value = MapPageObservation(overlay="world_selector")
        self.press_key.return_value = False
        with self.assertRaisesRegex(MapPageError, "收起世界选择菜单失败"):
            self.duel._ensure_map_page("world")
        self.assertFalse(self.context.duel_success_flag)

    def test_selector_remaining_open_is_bounded(self):
        self.locate.side_effect = None
        self.locate.return_value = MapPageObservation(overlay="world_selector")
        with self.assertRaises(MapPageError):
            self.duel._ensure_map_page("world")
        self.assertEqual(self.press_key.call_count, 3)
        self.click.assert_not_called()

    def test_gift_is_rechecked_until_closed_before_home_is_accepted(self):
        good = ScreenPoint(400, 700)
        gift = MapPageObservation(overlay="gift_received", overlay_action=good)
        self.locate.side_effect = [gift, gift, MapPageObservation(mode="home")]
        self.click.side_effect = None
        self.click.return_value = True
        self.duel._ensure_map_page("home")
        self.assertEqual(self.click.call_args_list, [mock.call(good), mock.call(good)])
        self.assertEqual(self.locate.call_count, 3)

    def test_startup_closes_leftover_gift_then_recovers_world(self):
        self.page = "home"
        good = ScreenPoint(400, 700)
        gift = MapPageObservation(overlay="gift_received", overlay_action=good)
        self.locate.side_effect = [gift, gift, MapPageObservation(mode="world")]
        self.click.side_effect = None
        self.click.return_value = True
        self.duel.prepare_task()
        self.click.assert_called_once_with(good)
        self.assertTrue(self.context.duel_success_flag)

    def test_persistent_gift_stops_after_three_confirmations(self):
        good = ScreenPoint(400, 700)
        self.locate.side_effect = None
        self.locate.return_value = MapPageObservation(
            overlay="gift_received", overlay_action=good
        )
        self.click.side_effect = None
        self.click.return_value = True
        with self.assertRaises(MapPageError):
            self.duel._ensure_map_page("home")
        self.assertEqual(self.click.call_args_list, [mock.call(good)] * 3)
        self.assertFalse(self.context.duel_success_flag)

    def test_gift_without_confirmed_button_does_not_click_background(self):
        self.locate.side_effect = None
        self.locate.return_value = MapPageObservation(overlay="gift_received")
        with self.assertRaises(MapPageError):
            self.duel._ensure_map_page("home")
        self.click.assert_not_called()
        self.press_key.assert_not_called()

    def test_gift_click_failure_stops_immediately(self):
        self.locate.side_effect = None
        self.locate.return_value = MapPageObservation(
            overlay="gift_received", overlay_action=ScreenPoint(400, 700)
        )
        self.click.side_effect = None
        self.click.return_value = False
        with self.assertRaisesRegex(MapPageError, "物品领取弹窗确认失败"):
            self.duel._ensure_map_page("home")
        self.assertEqual(self.locate.call_count, 1)
        self.assertFalse(self.context.duel_success_flag)

    def test_capture_error_after_gift_click_is_not_treated_as_closed(self):
        self.locate.side_effect = [
            MapPageObservation(overlay="gift_received", overlay_action=ScreenPoint(400, 700)),
            OSError("capture failed"),
        ]
        self.click.side_effect = None
        self.click.return_value = True
        with self.assertRaisesRegex(MapPageError, "识别异常"):
            self.duel._ensure_map_page("home")
        self.assertEqual(self.click.call_count, 1)
        self.assertFalse(self.context.duel_success_flag)


if __name__ == "__main__":
    unittest.main()
