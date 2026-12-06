import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import cv2
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from config.Config import Config  # noqa: E402
from constant import CommonConstants, DuelConstants, DuelistRoadConstants  # noqa: E402
from duel_module.BaseDuel import BaseDuel  # noqa: E402
from duel_module.DuelistRoadDuel import DuelistRoadDuel  # noqa: E402
from gui.YugiohGUI import YugiohGUI  # noqa: E402
from util import DuelistRoadArea  # noqa: E402
from util.DuelistRoadVision import RoadFrame  # noqa: E402
from util.MapPageDetector import ScreenPoint  # noqa: E402


class DuelistRoadVisionTest(unittest.TestCase):
    def place_template(self, frame, path, x, y):
        template = cv2.imdecode(
            np.fromfile(PROJECT_ROOT / path, dtype=np.uint8), cv2.IMREAD_COLOR
        )
        height, width = template.shape[:2]
        frame[y:y + height, x:x + width] = template
        return width, height

    def test_detects_title_start_and_duel_at_native_and_small_window_sizes(self):
        origin = (37, -29)
        native = np.zeros((1080, 1920, 3), dtype=np.uint8)
        self.place_template(native, DuelistRoadConstants.activity_title_img, 562, 44)
        start_x, start_y = 1010, 670
        start_width, start_height = self.place_template(
            native, DuelistRoadConstants.roulette_start_img, start_x, start_y
        )
        duel_x, duel_y = 916, 905
        duel_path = DuelConstants.duel_logo_dir + "auto duel 01.png"
        duel_width, duel_height = self.place_template(native, duel_path, duel_x, duel_y)

        for scale in (1.0, .57):
            with self.subTest(scale=scale):
                pixels = cv2.resize(native, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                frame = RoadFrame(pixels, origin)

                self.assertTrue(frame.find_activity())
                self.assertAlmostEqual(frame.scale, scale, delta=.02)
                start = frame.find_start()
                self.assertIsNotNone(start)
                self.assertFalse(frame.has_insufficient_keys())
                self.assertAlmostEqual(start.x, origin[0] + (start_x + start_width / 2) * scale, delta=4)
                self.assertAlmostEqual(start.y, origin[1] + (start_y + start_height / 2) * scale, delta=4)
                duel = frame.find_duel(auto_only=True)
                self.assertIsNotNone(duel)
                self.assertAlmostEqual(duel.x, origin[0] + (duel_x + duel_width / 2) * scale, delta=2)
                self.assertAlmostEqual(duel.y, origin[1] + (duel_y + duel_height / 2) * scale, delta=2)

    def test_gray_roulette_with_red_count_is_detected_at_multiple_scales(self):
        pixels = np.zeros((1124, 1332, 3), dtype=np.uint8)
        self.place_template(pixels, "tests/fixtures/duelist_road_insufficient_keys.png", 395, 684)
        for scale in (.57, 1.0, 1.25):
            with self.subTest(scale=scale):
                resized = cv2.resize(pixels, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                frame = RoadFrame(resized, (80, 40))
                self.assertTrue(frame.has_insufficient_keys())
                self.assertIsNone(frame.find_start())

        count = pixels[827:874, 451:581]
        red_count = count.copy()
        count[:] = cv2.cvtColor(count, cv2.COLOR_BGR2GRAY)[:, :, None]
        pixels[827:874, 681:811] = red_count
        self.assertFalse(RoadFrame(pixels).has_insufficient_keys())

        count[:] = red_count
        pixels[702:826, 430:598] = 0  # Keep both red regions and remove the Start letters.
        self.assertFalse(RoadFrame(pixels).has_insufficient_keys())

    def test_activity_title_and_start_text_in_header_do_not_authorize_start(self):
        pixels = np.zeros((1080, 1920, 3), dtype=np.uint8)
        self.place_template(pixels, DuelistRoadConstants.activity_title_img, 562, 44)
        self.place_template(pixels, DuelistRoadConstants.roulette_start_img, 1010, 120)
        frame = RoadFrame(pixels)

        self.assertTrue(frame.find_activity())
        self.assertIsNone(frame.find_start())

    def test_activity_title_at_left_edge_of_wide_window(self):
        pixels = np.zeros((1124, 1454, 3), dtype=np.uint8)
        self.place_template(pixels, DuelistRoadConstants.activity_title_img, 100, 98)

        self.assertTrue(RoadFrame(pixels).find_activity())

    def test_manual_duel_button_does_not_count_as_auto_duel(self):
        pixels = np.zeros((1080, 1920, 3), dtype=np.uint8)
        self.place_template(pixels, DuelConstants.duel_logo_dir + "duel 01.png", 916, 905)
        frame = RoadFrame(pixels)

        self.assertIsNotNone(frame.find_duel())
        self.assertIsNone(frame.find_duel(auto_only=True))

    def test_network_retry_uses_blue_button_location(self):
        pixels = np.zeros((1000, 1333, 3), dtype=np.uint8)
        path = 'img/guojifu/common/map_mode/network_retry.png'
        width, height = self.place_template(pixels, path, 582, 458)
        frame = RoadFrame(pixels, (20, 30))

        point = frame.find_network_retry()

        self.assertIsNotNone(point)
        self.assertAlmostEqual(point.x, 20 + 582 + width / 2, delta=1)
        self.assertAlmostEqual(point.y, 30 + 458 + height / 2, delta=1)

    def test_area_completion_banner_can_be_found_without_activity_title(self):
        pixels = np.zeros((1124, 1396, 3), dtype=np.uint8)
        width, height = self.place_template(
            pixels, DuelistRoadConstants.area_complete_img, 238, 325
        )
        frame = RoadFrame(pixels, (10, 20))

        self.assertFalse(frame.find_activity())
        point = frame.find_area_complete()
        self.assertIsNotNone(point)
        self.assertAlmostEqual(point.x, 10 + 238 + width / 2, delta=1)
        self.assertAlmostEqual(point.y, 20 + 325 + height / 2, delta=1)


class DuelistRoadAreaVisionTest(unittest.TestCase):
    def setUp(self):
        fixture = PROJECT_ROOT / "tests/fixtures"
        self.hud = cv2.imread(str(fixture / "duelist_road_area1_lap3_native.png"))
        self.menu = cv2.imread(str(fixture / "duelist_road_area_menu_native.png"))

    def test_episode_three_title_is_recognized_without_an_activity_hud(self):
        path = PROJECT_ROOT / "tests/fixtures/duelist_road_area4_episode3_native.png"
        pixels = cv2.imread(str(path))
        for scale in (1.0, .57):
            with self.subTest(scale=scale):
                scaled = cv2.resize(pixels, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                frame = RoadFrame(scaled, (151, 120))
                point = DuelistRoadArea.find_area_intro(frame)
                self.assertIsNotNone(point)
                self.assertAlmostEqual(point.x, 151 + 404 * scale, delta=5)
                self.assertAlmostEqual(point.y, 120 + 537 * scale, delta=5)
                if scale == .57:
                    dialogue_path = PROJECT_ROOT / "tests/fixtures/duelist_road_area4_episode3_dialogue.jpg"
                    dialogue = RoadFrame(cv2.imread(str(dialogue_path)), scale=frame.scale)
                    fast_forward = dialogue.find(CommonConstants.dialog_fast_forward_img)
                    self.assertIsNotNone(fast_forward)
                    self.assertAlmostEqual(fast_forward.x, 749, delta=3)
                    self.assertAlmostEqual(fast_forward.y, 451, delta=3)

        self.assertIsNone(DuelistRoadArea.find_area_intro(RoadFrame(self.hud)))
        self.assertIsNone(DuelistRoadArea.find_area_intro(RoadFrame(self.menu)))

    def test_finds_fast_forward_without_a_title_scale(self):
        pixels = cv2.imread(str(PROJECT_ROOT / "tests/fixtures/duelist_road_area4_episode3_dialogue.jpg"))
        frame = RoadFrame(pixels, origin=(40, 70))

        point = frame.find_dialogue_control(CommonConstants.dialog_fast_forward_img)

        self.assertIsNotNone(point)
        self.assertAlmostEqual(point.x, 789, delta=3)
        self.assertAlmostEqual(point.y, 521, delta=3)

    def test_future_episode_title_is_recognized_over_the_bright_sky(self):
        path = PROJECT_ROOT / "tests/fixtures/duelist_road_future_episode1_native.png"
        pixels = cv2.imread(str(path))
        for scale in (.57, 1.0, 1.25):
            with self.subTest(scale=scale):
                scaled = cv2.resize(pixels, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                frame = RoadFrame(scaled, (0, 126))
                point = DuelistRoadArea.find_area_intro(frame)
                self.assertIsNotNone(point)
                self.assertAlmostEqual(point.x, 379 * scale, delta=4)
                self.assertAlmostEqual(point.y, 126 + 536 * scale, delta=4)
                self.assertAlmostEqual(frame.scale, scale, delta=.02)

        pixels[540:573, 340:418] = 0
        self.assertIsNone(DuelistRoadArea.find_area_intro(RoadFrame(pixels)))

    def test_visible_area_two_survives_resampling_with_shifted_capture(self):
        for scale in (136 / 137, 1.0, 138 / 137):
            page = DuelistRoadArea.detect_area_page(RoadFrame(self.hud, scale=scale))
            self.assertIsNotNone(page)
            for shift in (0, 1, 2):
                with self.subTest(scale=scale, shift=shift):
                    pixels = cv2.copyMakeBorder(
                        self.menu, shift, 0, shift, 0, cv2.BORDER_CONSTANT
                    )
                    result = DuelistRoadArea.detect_area_menu(RoadFrame(pixels, (100, 200)), page)
                    self.assertIsNotNone(result)
                    self.assertIsNotNone(result.next_area)
                    self.assertAlmostEqual(result.next_area.x, 500 + shift, delta=5)
                    self.assertAlmostEqual(result.next_area.y, 741 + shift, delta=4)
                    self.assertFalse(result.unavailable)

    def test_area_badge_edge_requires_aligned_label(self):
        page = DuelistRoadArea.detect_area_page(RoadFrame(self.hud))
        for displaced in (False, True):
            with self.subTest(displaced=displaced):
                pixels = self.menu.copy()
                label = pixels[456:482, 165:215].copy()
                pixels[456:482, 165:215] = 0
                if displaced:
                    pixels[476:502, 165:215] = label
                result = DuelistRoadArea.detect_area_menu(RoadFrame(pixels), page)
                self.assertIsNotNone(result)
                self.assertIsNone(result.next_area)
                self.assertFalse(result.unavailable)

    def test_full_area_menu_back_scales_with_window_and_rejects_back_alone(self):
        for scale in (.57, 1.0):
            with self.subTest(scale=scale):
                pixels = cv2.resize(
                    self.menu, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR
                )
                point = DuelistRoadArea.find_area_menu_back(RoadFrame(pixels, (10, 20)))
                self.assertIsNotNone(point)
                self.assertAlmostEqual(point.x, 10 + 52 * scale, delta=3)
                self.assertAlmostEqual(point.y, 20 + 1036 * scale, delta=3)

        back_only = np.zeros_like(self.menu)
        template = cv2.imread(str(PROJECT_ROOT /
            "img/guojifu/event/duelist road logos/area_menu_back.png"))
        back_only[1017:1055, 25:80] = template
        self.assertIsNone(DuelistRoadArea.find_area_menu_back(RoadFrame(back_only)))

    def test_cropped_unlock_menu_identifies_area_three_and_unlocked_area_four(self):
        fixture = PROJECT_ROOT / "tests/fixtures/duelist_road_area3_unlock_menu.png"
        pixels = cv2.imread(str(fixture))
        frame = RoadFrame(pixels, (100, 200))
        scale = 137 / 78
        gray = DuelistRoadArea._normalized(frame.gray, scale)
        badge = gray[267:280, 108:146]
        page = DuelistRoadArea.AreaPage(mock.sentinel.switch, badge, None, scale)

        self.assertFalse(frame.find_activity())
        back = DuelistRoadArea.find_area_menu_back(frame)
        self.assertAlmostEqual(back.x, 174, delta=3)
        self.assertAlmostEqual(back.y, 1064, delta=3)
        menu = DuelistRoadArea.detect_area_menu(frame, page)
        self.assertAlmostEqual(menu.current_area.x, 522, delta=4)
        self.assertAlmostEqual(menu.current_area.y, 750, delta=4)
        self.assertAlmostEqual(menu.next_area.x, 522, delta=4)
        self.assertAlmostEqual(menu.next_area.y, 553, delta=4)
        self.assertFalse(menu.unavailable)

        # The deadline alone cannot authorize clicking Back.
        pixels[761:834, 33:280] = 0
        self.assertIsNone(DuelistRoadArea.find_area_menu_back(RoadFrame(pixels)))


class DuelistRoadDuelTest(unittest.TestCase):
    def setUp(self):
        self.runtime_context = SimpleNamespace(
            duel_success_flag=True,
            duel_loc=None,
            end_duel_loc=SimpleNamespace(x=100, y=200),
        )
        config = SimpleNamespace(duelist_road_switch_area=True, duelist_road_laps_before_switch=2)
        self.duel = DuelistRoadDuel(config, self.runtime_context)
        self.read_frame = self.enterContext(mock.patch.object(self.duel, "_read_frame"))
        self.click = self.enterContext(mock.patch(
            "duel_module.DuelistRoadDuel.ClickUtils.click_by_location", return_value=True
        ))
        self.sleep = self.enterContext(mock.patch("duel_module.DuelistRoadDuel.task_sleep"))
        self.title_frame = self.frame(activity=True)
        self.detect_area_page = self.enterContext(
            mock.patch.object(DuelistRoadArea, "detect_area_page", return_value=None)
        )
        self.find_area_menu_back = self.enterContext(
            mock.patch.object(DuelistRoadArea, "find_area_menu_back", return_value=None)
        )
        self.current_lap = self.enterContext(
            mock.patch.object(DuelistRoadArea, "read_current_lap", return_value=None)
        )
        self.story_intro = self.enterContext(
            mock.patch.object(DuelistRoadArea, "find_area_intro", return_value=None)
        )

    @staticmethod
    def frame(*, activity=False, start=None, duel=None, insufficient_keys=False):
        frame = mock.Mock(spec=RoadFrame, scale=.57)
        frame.find_activity.return_value = activity
        frame.find_start.return_value = start
        frame.find_duel.return_value = duel
        frame.find.return_value = None
        frame.find_dialogue_control.return_value = None
        frame.find_hao.return_value = None
        frame.find_network_retry.return_value = None
        frame.find_area_complete.return_value = None
        frame.has_insufficient_keys.return_value = insufficient_keys
        return frame

    def test_prepare_stops_before_any_click_when_keys_are_insufficient(self):
        empty_keys = self.frame(insufficient_keys=True)
        for frames in ([empty_keys], [self.title_frame, empty_keys]):
            with self.subTest(title_visible=len(frames) == 2):
                self.read_frame.reset_mock(side_effect=True)
                self.read_frame.side_effect = frames

                self.duel.prepare()

                self.assertTrue(self.duel.insufficient_keys)
                self.assertFalse(self.runtime_context.duel_success_flag)
                self.assertIsNone(self.runtime_context.duel_loc)
                self.assertEqual(self.read_frame.call_count, len(frames))
                self.click.assert_not_called()
                self.sleep.assert_not_called()

    def test_after_duel_stops_before_using_settlement_fallback_when_keys_are_insufficient(self):
        empty_keys = self.frame(insufficient_keys=True)
        self.read_frame.side_effect = [empty_keys]

        self.duel.after_duel()

        self.assertTrue(self.duel.insufficient_keys)
        self.assertFalse(self.runtime_context.duel_success_flag)
        self.click.assert_not_called()
        self.sleep.assert_not_called()

    def test_area_load_stops_on_exhausted_roulette_in_selected_area(self):
        page = mock.sentinel.selected_area
        empty_keys = self.frame(insufficient_keys=True)
        self.detect_area_page.return_value = page
        self.read_frame.side_effect = [empty_keys]
        with mock.patch.object(DuelistRoadArea, "same_area", return_value=True):
            self.assertFalse(self.duel._wait_for_area_ready(1.0, mock.sentinel.badge))

        self.assertTrue(self.duel.insufficient_keys)
        self.click.assert_not_called()
        self.sleep.assert_not_called()

    def test_prepare_dismisses_completion_overlay_before_reading_activity(self):
        self.detect_area_page.return_value = mock.sentinel.area
        complete_loc = SimpleNamespace(x=445, y=433)
        overlay = self.frame()
        overlay.find_area_complete.return_value = complete_loc
        start_loc = SimpleNamespace(x=600, y=700)
        duel_loc = SimpleNamespace(x=650, y=800)
        self.read_frame.side_effect = [
            overlay, self.title_frame, self.frame(start=start_loc), self.frame(duel=duel_loc)
        ]

        self.duel.prepare()

        self.assertEqual(self.click.call_args_list, [mock.call(complete_loc), mock.call(start_loc)])
        self.assertIs(self.runtime_context.duel_loc, duel_loc)
        self.assertTrue(self.runtime_context.duel_success_flag)

    def test_prepare_dismisses_late_completion_overlay_before_round_entry(self):
        self.detect_area_page.return_value = mock.sentinel.area
        complete_loc = SimpleNamespace(x=445, y=433)
        overlay = self.frame(start=mock.sentinel.obscured_start)
        overlay.find_area_complete.return_value = complete_loc
        start_loc = SimpleNamespace(x=600, y=700)
        duel_loc = SimpleNamespace(x=650, y=800)
        self.read_frame.side_effect = [
            self.title_frame, overlay, self.frame(start=start_loc), self.frame(duel=duel_loc)
        ]

        self.duel.prepare()

        self.assertEqual(self.click.call_args_list, [mock.call(complete_loc), mock.call(start_loc)])
        overlay.find_start.assert_not_called()
        self.assertIs(self.runtime_context.duel_loc, duel_loc)

    def test_prepare_returns_from_area_menu_after_completion(self):
        self.detect_area_page.return_value = mock.sentinel.area
        complete_loc = SimpleNamespace(x=445, y=433)
        back_loc = SimpleNamespace(x=149, y=1085)
        overlay = self.frame()
        overlay.find_area_complete.return_value = complete_loc
        menu = self.frame()
        self.find_area_menu_back.side_effect = lambda frame: back_loc if frame is menu else None
        start_loc = SimpleNamespace(x=600, y=700)
        duel_loc = SimpleNamespace(x=650, y=800)
        self.read_frame.side_effect = [
            overlay, menu, self.title_frame, self.frame(start=start_loc),
            self.frame(duel=duel_loc),
        ]

        self.duel.prepare()

        self.assertEqual(self.click.call_args_list, [
            mock.call(complete_loc), mock.call(back_loc), mock.call(start_loc),
        ])
        self.assertIs(self.runtime_context.duel_loc, duel_loc)
        self.assertTrue(self.runtime_context.duel_success_flag)

    def test_after_duel_dismisses_completion_overlay_before_accepting_start(self):
        self.detect_area_page.return_value = mock.sentinel.area
        complete_loc = SimpleNamespace(x=445, y=433)
        overlay = self.frame(start=mock.sentinel.obscured_start)
        overlay.find_area_complete.return_value = complete_loc
        self.read_frame.side_effect = [overlay, self.frame(start=mock.sentinel.start)]

        self.duel.after_duel()

        self.click.assert_called_once_with(complete_loc)
        overlay.find_start.assert_not_called()
        self.assertTrue(self.runtime_context.duel_success_flag)

    def test_after_duel_closes_fragment_notice_during_unlock_wait_then_switches_on_lap_three(self):
        fixture = PROJECT_ROOT / "tests/fixtures/duelist_road_fragment_notice_native.png"
        notice = RoadFrame(cv2.imread(str(fixture)), (60, 37))
        overlay = self.frame()
        overlay.find_area_complete.return_value = mock.sentinel.reward
        area = SimpleNamespace(switch=mock.sentinel.switch)
        self.detect_area_page.return_value = area
        self.current_lap.return_value = 3
        self.read_frame.side_effect = [
            overlay, self.frame(), notice, self.frame(start=mock.sentinel.start),
        ]

        with mock.patch.object(self.duel, "_select_next_area") as select_next:
            self.duel.after_duel()

        self.assertEqual(self.click.call_args_list, [
            mock.call(mock.sentinel.reward), mock.call(ScreenPoint(465, 732)),
            mock.call(mock.sentinel.switch),
        ])
        select_next.assert_called_once_with(area, 3)
        self.assertTrue(self.runtime_context.duel_success_flag)
        self.assertFalse(self.duel._area_transition_pending)

    def test_switch_waits_until_configured_laps_are_complete(self):
        config = SimpleNamespace(duelist_road_switch_area=True, duelist_road_laps_before_switch=4)
        duel = DuelistRoadDuel(config, self.runtime_context)
        config.duelist_road_laps_before_switch = 1
        area = SimpleNamespace(switch=mock.sentinel.switch)
        self.detect_area_page.return_value = area
        self.current_lap.side_effect = [4, 5]

        with mock.patch.object(duel, "_select_next_area") as select_next:
            self.assertFalse(duel._advance_area_if_due(mock.sentinel.frame, 0))
            self.click.assert_not_called()
            self.assertTrue(duel._advance_area_if_due(mock.sentinel.frame, 0))

        self.click.assert_called_once_with(area.switch)
        select_next.assert_called_once_with(area, 5)

    def test_disabled_switch_still_recovers_from_automatic_area_menu(self):
        self.duel.switch_area = False
        self.detect_area_page.return_value = mock.sentinel.area
        self.find_area_menu_back.side_effect = [mock.sentinel.back, None]
        self.read_frame.side_effect = [self.frame(), self.frame(start=mock.sentinel.start)]

        self.duel.after_duel()

        self.click.assert_called_once_with(mock.sentinel.back)
        self.current_lap.assert_not_called()
        self.assertIs(self.duel._last_area, mock.sentinel.area)
        self.assertFalse(self.duel._area_transition_pending)
        self.assertTrue(self.runtime_context.duel_success_flag)

    def test_prepare_closes_open_popup_before_using_round_entry(self):
        popup = self.frame(start=mock.sentinel.obscured_start)
        popup.find.side_effect = {CommonConstants.close_button_img: mock.sentinel.close}.get
        self.read_frame.side_effect = [
            self.title_frame, popup, self.frame(duel=mock.sentinel.duel),
        ]

        self.duel.prepare()

        self.click.assert_called_once_with(mock.sentinel.close)
        popup.find_start.assert_not_called()
        self.assertIs(self.runtime_context.duel_loc, mock.sentinel.duel)

    def test_after_duel_returns_from_area_menu_before_completing_round(self):
        self.detect_area_page.return_value = mock.sentinel.area
        back_loc = SimpleNamespace(x=149, y=1085)
        menu = self.frame()
        self.find_area_menu_back.side_effect = lambda frame: back_loc if frame is menu else None
        self.read_frame.side_effect = [menu, self.frame(start=mock.sentinel.start)]

        self.duel.after_duel()

        self.click.assert_called_once_with(back_loc)
        self.assertTrue(self.runtime_context.duel_success_flag)

    @mock.patch.object(DuelistRoadArea, "detect_area_menu")
    def test_prepare_waits_out_unlock_animation_and_reopens_current_area_on_lap_two(self, detect_menu):
        self.duel._last_area = mock.sentinel.area_three_page
        self.current_lap.return_value = 2
        self.detect_area_page.side_effect = [None, mock.sentinel.area_three_page]
        overlay = self.frame()
        overlay.find_area_complete.return_value = mock.sentinel.reward
        animation = self.frame()
        stale_start = self.frame(start=mock.sentinel.obscured_start)
        menu = self.frame()
        self.find_area_menu_back.side_effect = lambda frame: mock.sentinel.back if frame is menu else None
        detect_menu.return_value = DuelistRoadArea.AreaMenu(
            mock.sentinel.back, next_area=mock.sentinel.area_four,
            current_area=mock.sentinel.area_three,
        )
        self.read_frame.side_effect = [
            self.title_frame, overlay, stale_start,
            *([animation] * self.duel.PREPARE_RECOVERY_RETRIES),
            menu, self.frame(start=mock.sentinel.start), self.frame(duel=mock.sentinel.duel),
        ]

        self.duel.prepare()

        self.assertEqual(self.click.call_args_list, [
            mock.call(mock.sentinel.reward), mock.call(mock.sentinel.area_three),
            mock.call(mock.sentinel.start),
        ])
        self.assertTrue(self.runtime_context.duel_success_flag)
        self.assertIs(self.runtime_context.duel_loc, mock.sentinel.duel)
        detect_menu.assert_called_once_with(menu, mock.sentinel.area_three_page)

    def test_prepare_clicks_start_once_and_waits_for_duel_button(self):
        start_loc = SimpleNamespace(x=400, y=600)
        duel_loc = SimpleNamespace(x=410, y=610)
        start_frame = self.frame(start=start_loc)
        duel_frame = self.frame(duel=duel_loc)
        self.read_frame.side_effect = [self.title_frame, start_frame, duel_frame]

        self.duel.prepare()

        self.title_frame.find_activity.assert_called_once_with()
        start_frame.find_start.assert_called_once_with()
        duel_frame.find_duel.assert_called_once_with()
        self.click.assert_called_once_with(start_loc)
        self.assertEqual(self.duel.activity_scale, self.title_frame.scale)
        self.assertIs(self.runtime_context.duel_loc, duel_loc)
        self.assertTrue(self.runtime_context.duel_success_flag)
        self.sleep.assert_not_called()

    def test_prepare_uses_existing_duel_button_without_clicking_start(self):
        duel_loc = SimpleNamespace(x=410, y=610)
        duel_frame = self.frame(duel=duel_loc)
        self.read_frame.side_effect = [self.title_frame, duel_frame]

        self.duel.prepare()

        self.assertIs(self.runtime_context.duel_loc, duel_loc)
        duel_frame.find_start.assert_not_called()
        self.click.assert_not_called()

    def test_prepare_recovers_area_reward_after_start_and_uses_fresh_entry(self):
        overlay = self.frame(duel=mock.sentinel.obscured_duel)
        overlay.find_area_complete.return_value = mock.sentinel.reward
        menu = self.frame()
        self.find_area_menu_back.side_effect = (
            lambda frame: mock.sentinel.back if frame is menu else None
        )
        close = self.frame()
        close.find.side_effect = {CommonConstants.close_button_img: mock.sentinel.close}.get
        self.detect_area_page.return_value = mock.sentinel.area
        self.enterContext(mock.patch.object(
            DuelistRoadArea, "detect_area_menu",
            return_value=SimpleNamespace(current_area=mock.sentinel.current_area),
        ))
        self.duel.switch_area = False
        self.read_frame.side_effect = [
            self.title_frame, self.frame(start=mock.sentinel.start), overlay,
            self.frame(), menu, close, self.frame(start=mock.sentinel.recovered_start),
            self.frame(duel=mock.sentinel.duel),
        ]

        self.duel.prepare()

        self.assertEqual(self.click.call_args_list, [
            mock.call(mock.sentinel.start), mock.call(mock.sentinel.reward),
            mock.call(mock.sentinel.current_area), mock.call(mock.sentinel.close),
            mock.call(mock.sentinel.recovered_start),
        ])
        overlay.find_duel.assert_not_called()
        self.assertIs(self.runtime_context.duel_loc, mock.sentinel.duel)
        self.assertTrue(self.runtime_context.duel_success_flag)
        self.assertFalse(self.duel._area_transition_pending)

    def test_prepare_uses_pending_duel_after_late_area_reward(self):
        overlay = self.frame()
        overlay.find_area_complete.return_value = mock.sentinel.reward
        self.detect_area_page.return_value = mock.sentinel.area
        self.read_frame.side_effect = [
            self.title_frame, self.frame(start=mock.sentinel.start), overlay,
            self.frame(duel=mock.sentinel.duel),
        ]

        self.duel.prepare()

        self.assertEqual(self.click.call_args_list, [
            mock.call(mock.sentinel.start), mock.call(mock.sentinel.reward),
        ])
        self.assertIs(self.runtime_context.duel_loc, mock.sentinel.duel)

    def test_prepare_stops_when_each_start_is_interrupted_by_area_reward(self):
        overlay = self.frame()
        overlay.find_area_complete.return_value = mock.sentinel.reward
        self.detect_area_page.return_value = mock.sentinel.area
        self.read_frame.side_effect = [
            self.title_frame, self.frame(start=mock.sentinel.start), overlay,
            self.frame(start=mock.sentinel.recovered_start), overlay,
        ]

        with self.assertRaisesRegex(RuntimeError, "反复出现区域结算"):
            self.duel.prepare()

        self.assertEqual(self.click.call_args_list, [
            mock.call(mock.sentinel.start), mock.call(mock.sentinel.reward),
            mock.call(mock.sentinel.recovered_start), mock.call(mock.sentinel.reward),
        ])
        self.assertFalse(self.runtime_context.duel_success_flag)

    @mock.patch.object(DuelistRoadDuel, "ACTIVITY_PAGE_RETRIES", 2)
    def test_prepare_fails_when_activity_page_is_not_open(self):
        self.read_frame.return_value = self.frame()

        with self.assertRaisesRegex(RuntimeError, "未识别到决斗者之路活动页"):
            self.duel.prepare()

        self.assertEqual(self.read_frame.call_count, 2)
        self.click.assert_not_called()
        self.assertFalse(self.runtime_context.duel_success_flag)
        self.assertIsNone(self.runtime_context.duel_loc)

    def test_prepare_resumes_from_episode_title_between_rounds(self):
        intro = self.frame()
        self.story_intro.side_effect = lambda frame: mock.sentinel.intro if frame is intro else None
        dialogue = self.frame()
        dialogue.find_dialogue_control.side_effect = {
            CommonConstants.dialog_fast_forward_img: mock.sentinel.skip,
        }.get
        self.detect_area_page.return_value = mock.sentinel.area_four
        self.read_frame.side_effect = [
            intro, *([self.frame()] * self.duel.ACTIVITY_PAGE_RETRIES), dialogue,
            intro, dialogue,
            self.title_frame, self.frame(start=mock.sentinel.start), self.frame(duel=mock.sentinel.duel),
        ]

        self.duel.prepare()

        self.assertEqual(self.click.call_args_list, [
            mock.call(mock.sentinel.intro), mock.call(mock.sentinel.skip),
            mock.call(mock.sentinel.intro), mock.call(mock.sentinel.skip),
            mock.call(mock.sentinel.start),
        ])
        self.assertIs(self.runtime_context.duel_loc, mock.sentinel.duel)
        self.assertFalse(self.duel._story_pending)

    def test_restart_advances_dialogue_without_observing_the_episode_title(self):
        self.runtime_context.duel_success_flag = False
        startup = BaseDuel(SimpleNamespace(duel_type="duelist_road"), self.runtime_context)
        with mock.patch.object(startup, "_dismiss_appearance_popup"), mock.patch(
            "duel_module.BaseDuel.MapPageDetector.read_map_page"
        ) as read_map_page:
            startup.prepare_task()
        read_map_page.assert_not_called()

        dialogue = self.frame()
        dialogue.find_dialogue_control.side_effect = {
            CommonConstants.dialog_fast_forward_img: mock.sentinel.skip,
            CommonConstants.dialog_mark_img: mock.sentinel.dialogue,
        }.get
        self.detect_area_page.return_value = mock.sentinel.area_four
        self.read_frame.side_effect = [
            dialogue, *([self.frame()] * self.duel.ACTIVITY_PAGE_RETRIES),
            self.title_frame, self.frame(duel=mock.sentinel.duel),
        ]

        self.duel.prepare()

        self.click.assert_called_once_with(mock.sentinel.skip)
        self.assertIs(self.runtime_context.duel_loc, mock.sentinel.duel)
        self.assertTrue(self.runtime_context.duel_success_flag)
        self.assertFalse(self.duel._story_pending)

    @mock.patch.object(DuelistRoadDuel, "AREA_LOAD_RETRIES", 3)
    def test_prepare_keeps_settlement_coordinates_blocked_during_stalled_dialogue(self):
        dialogue = self.frame(duel=mock.sentinel.background_duel)
        dialogue.find_dialogue_control.side_effect = {
            CommonConstants.dialog_mark_img: mock.sentinel.dialogue,
        }.get
        self.read_frame.side_effect = [self.title_frame, dialogue, self.frame(), self.frame()]
        self.click.return_value = False

        with self.assertRaisesRegex(RuntimeError, "剧情结束超时"):
            self.duel.prepare()

        self.click.assert_called_once_with(mock.sentinel.dialogue)
        dialogue.find_duel.assert_not_called()
        self.assertFalse(self.runtime_context.duel_success_flag)

    @mock.patch.object(DuelistRoadDuel, "AREA_LOAD_RETRIES", 3)
    def test_prepare_stops_when_episode_never_reaches_activity_page(self):
        self.read_frame.return_value = self.frame()
        self.story_intro.side_effect = [mock.sentinel.intro, None, None]

        with self.assertRaisesRegex(RuntimeError, "剧情结束超时"):
            self.duel.prepare()

        self.click.assert_called_once_with(mock.sentinel.intro)
        self.assertFalse(self.runtime_context.duel_success_flag)

    def test_after_duel_advances_episode_without_using_settlement_coordinates(self):
        intro = self.frame()
        self.story_intro.side_effect = lambda frame: mock.sentinel.intro if frame is intro else None
        dialogue = self.frame()
        dialogue.find_dialogue_control.side_effect = {
            CommonConstants.dialog_mark_img: mock.sentinel.dialogue,
        }.get
        self.detect_area_page.return_value = mock.sentinel.area_four
        self.read_frame.side_effect = [intro, self.frame(), dialogue, self.frame(start=mock.sentinel.start)]

        self.duel.after_duel()

        self.assertEqual(self.click.call_args_list, [
            mock.call(mock.sentinel.intro), mock.call(mock.sentinel.dialogue),
        ])
        self.assertTrue(self.runtime_context.duel_success_flag)
        self.assertFalse(self.duel._story_pending)

    @mock.patch.object(DuelistRoadDuel, "ROULETTE_RESULT_RETRIES", 3)
    def test_prepare_fails_when_roulette_never_produces_duel_button(self):
        start_loc = SimpleNamespace(x=400, y=600)
        pending_frame = self.frame()
        self.read_frame.side_effect = [
            self.title_frame, self.frame(start=start_loc),
            pending_frame, pending_frame, pending_frame,
        ]

        self.duel.prepare()

        self.click.assert_called_once_with(start_loc)
        self.assertEqual(pending_frame.find_duel.call_count, 3)
        self.assertEqual(self.sleep.call_count, 3)
        self.assertFalse(self.runtime_context.duel_success_flag)
        self.assertIsNone(self.runtime_context.duel_loc)

    def test_after_duel_advances_settlement_until_roulette_start(self):
        next_loc = SimpleNamespace(x=30, y=30)
        settlement_frame = self.frame(activity=True)
        settlement_frame.find.side_effect = {CommonConstants.next_step_img: next_loc}.get
        start_frame = self.frame(start=SimpleNamespace(x=20, y=20))
        self.read_frame.side_effect = [settlement_frame, start_frame]

        self.duel.after_duel()

        self.click.assert_called_once_with(next_loc)
        start_frame.find.assert_not_called()
        self.assertTrue(self.runtime_context.duel_success_flag)
        self.assertIsNone(self.runtime_context.duel_loc)
        self.sleep.assert_called_once_with(self.duel.RETRY_INTERVAL_SECONDS)

    def test_after_duel_retries_network_before_settlement_fallback(self):
        retry = SimpleNamespace(x=710, y=500)
        error_frame = self.frame()
        error_frame.find_network_retry.return_value = retry
        ready_frame = self.frame(start=SimpleNamespace(x=620, y=450))
        self.read_frame.side_effect = [error_frame, ready_frame]

        self.duel.after_duel()

        self.click.assert_called_once_with(retry)
        error_frame.find_start.assert_not_called()
        error_frame.find.assert_not_called()
        self.assertTrue(self.runtime_context.duel_success_flag)

    @mock.patch.object(DuelistRoadDuel, 'NETWORK_RETRY_MAX_ATTEMPTS', 2)
    def test_after_duel_stops_after_bounded_network_retries(self):
        retry = SimpleNamespace(x=710, y=500)
        error_frame = self.frame()
        error_frame.find_network_retry.return_value = retry
        self.read_frame.return_value = error_frame

        with self.assertRaisesRegex(RuntimeError, '网络重试弹窗持续出现'):
            self.duel.after_duel()

        self.assertEqual(self.click.call_count, 2)
        self.assertFalse(self.runtime_context.duel_success_flag)
        error_frame.find_start.assert_not_called()

    @mock.patch.object(DuelistRoadArea, "read_current_lap")
    def test_after_duel_stays_before_the_third_lap(self, current_lap):
        self.read_frame.return_value = self.frame(start=SimpleNamespace(x=20, y=20))
        self.detect_area_page.return_value = mock.sentinel.area

        for lap in (None, 1, 2):
            with self.subTest(lap=lap):
                current_lap.return_value = lap
                self.duel.after_duel()
                self.click.assert_not_called()
                self.assertTrue(self.runtime_context.duel_success_flag)

    @mock.patch.object(DuelistRoadArea, "find_area_intro", return_value=None)
    @mock.patch.object(DuelistRoadArea, "detect_area_menu")
    @mock.patch.object(DuelistRoadArea, "read_current_lap")
    def test_prepare_switches_on_third_lap_even_with_a_pending_duel(
        self, current_lap, detect_menu, find_intro,
    ):
        badge = np.arange(13 * 38, dtype=np.uint8).reshape((13, 38))
        previous_area = DuelistRoadArea.AreaPage(
            mock.sentinel.switch, 255 - badge, np.empty((0, 0)), 1.0
        )
        new_area = previous_area._replace(badge=badge)
        self.detect_area_page.side_effect = [previous_area, new_area, new_area]
        detect_menu.return_value = DuelistRoadArea.AreaMenu(
            mock.sentinel.back, mock.sentinel.next, badge
        )
        intro_frame = self.frame()
        find_intro.side_effect = lambda frame: mock.sentinel.intro if frame is intro_frame else None
        current_lap.side_effect = [3, None]
        self.read_frame.side_effect = [
            self.title_frame, self.frame(duel=mock.sentinel.old_duel),
            self.frame(), intro_frame, self.frame(start=mock.sentinel.new_start),
            self.frame(start=mock.sentinel.new_start), self.frame(duel=mock.sentinel.duel),
        ]

        self.duel.prepare()

        self.assertEqual(self.click.call_args_list, [
            mock.call(mock.sentinel.switch), mock.call(mock.sentinel.next),
            mock.call(mock.sentinel.intro), mock.call(mock.sentinel.new_start),
        ])
        self.assertTrue(self.runtime_context.duel_success_flag)
        self.assertIs(self.runtime_context.duel_loc, mock.sentinel.duel)

    @mock.patch.object(DuelistRoadArea, "find_area_intro")
    @mock.patch.object(DuelistRoadArea, "same_area")
    def test_area_intro_is_clicked_before_checking_area_page(self, same_area, find_intro):
        new_page = mock.sentinel.new_page
        self.detect_area_page.return_value = new_page
        find_intro.side_effect = [mock.sentinel.intro, None]
        same_area.side_effect = [True, False]
        self.read_frame.side_effect = [
            self.frame(), self.frame(start=mock.sentinel.start),
        ]

        with mock.patch.object(DuelistRoadDuel, "AREA_LOAD_RETRIES", 2):
            ready = self.duel._wait_for_area_ready(
                1.0, mock.sentinel.badge, previous_badge=mock.sentinel.old_badge,
            )

        self.assertTrue(ready)
        self.click.assert_called_once_with(mock.sentinel.intro)
        self.assertEqual(self.detect_area_page.call_count, 1)

    @mock.patch.object(DuelistRoadArea, "detect_area_menu")
    @mock.patch.object(DuelistRoadArea, "read_current_lap", return_value=4)
    def test_after_duel_returns_to_current_area_when_next_is_locked(self, current_lap, detect_menu):
        badge = np.arange(13 * 38, dtype=np.uint8).reshape((13, 38))
        self.detect_area_page.return_value = DuelistRoadArea.AreaPage(
            mock.sentinel.switch, badge, np.empty((0, 0)), 1.0
        )
        self.read_frame.side_effect = [
            self.frame(start=mock.sentinel.start), self.frame(),
            self.frame(start=mock.sentinel.start), self.frame(start=mock.sentinel.start),
        ]
        detect_menu.return_value = DuelistRoadArea.AreaMenu(mock.sentinel.back, unavailable=True)

        self.duel.after_duel()
        self.duel.after_duel()

        self.assertEqual(self.click.call_args_list, [
            mock.call(mock.sentinel.switch), mock.call(mock.sentinel.back),
        ])
        self.assertTrue(self.runtime_context.duel_success_flag)

    def test_select_next_area_scrolls_to_reveal_area_four_above_area_three(self):
        fixtures = PROJECT_ROOT / "tests/fixtures"
        clipped = RoadFrame(cv2.imread(str(
            fixtures / "duelist_road_area4_clipped_above_native.png"
        )), (106, 102))
        revealed = RoadFrame(cv2.imread(str(
            fixtures / "duelist_road_area3_unlock_menu.png"
        )), (85, 252))
        scale = 137 / 78
        gray = DuelistRoadArea._normalized(revealed.gray, scale)
        area = DuelistRoadArea.AreaPage(None, gray[267:280, 108:146], None, scale)

        for wheel_moved_menu in (True, False):
            with self.subTest(wheel_moved_menu=wheel_moved_menu):
                self.click.reset_mock()
                self.read_frame.side_effect = (
                    [clipped, revealed] if wheel_moved_menu else [clipped, clipped, revealed]
                )
                with (
                    mock.patch("duel_module.DuelistRoadDuel.pyautogui") as mouse,
                    mock.patch.object(self.duel, "_wait_for_area_ready", return_value=True) as ready,
                ):
                    self.duel._select_next_area(area, 3)

                mouse.moveTo.assert_called()
                x, y = mouse.moveTo.call_args.args
                self.assertAlmostEqual(x, 508, delta=5)
                self.assertAlmostEqual(y, 639, delta=5)
                expected_scroll = [mock.call.moveTo(x, y), mock.call.scroll(self.duel.AREA_SCROLL_UP)]
                self.assertEqual(mouse.method_calls, expected_scroll * (1 if wheel_moved_menu else 2))
                self.click.assert_called_once()
                clicked = self.click.call_args.args[0]
                self.assertAlmostEqual(clicked.x, 507, delta=4)
                self.assertAlmostEqual(clicked.y, 605, delta=4)
                ready.assert_called_once()

    def test_centered_area_menu_scrolls_when_back_is_outside_old_region_or_clipped(self):
        fixtures = PROJECT_ROOT / "tests/fixtures"
        before = cv2.imread(str(fixtures / "duelist_road_area4_centered_before_scroll.jpg"))
        after = cv2.imread(str(fixtures / "duelist_road_area4_centered_after_scroll.jpg"))
        gray = cv2.cvtColor(
            cv2.imread(str(fixtures / "duelist_road_area3_unlock_menu.png")),
            cv2.COLOR_BGR2GRAY,
        )
        badge = DuelistRoadArea._normalized(gray, 137 / 78)[267:280, 108:146]
        area = DuelistRoadArea.AreaPage(None, badge, None, 1.0)

        for height in (before.shape[0], 600):
            with self.subTest(height=height):
                self.click.reset_mock()
                frames = [RoadFrame(pixels[:height], (5, 123)) for pixels in (before, after)]
                observed = DuelistRoadArea.detect_area_menu(frames[0], area)
                if height == before.shape[0]:
                    self.assertGreater(observed.back.x - 5 + 27, before.shape[1] // 3)
                else:
                    self.assertIsNone(observed.back)
                self.assertIsNone(observed.next_area)
                self.read_frame.side_effect = frames
                with (
                    mock.patch("duel_module.DuelistRoadDuel.pyautogui") as mouse,
                    mock.patch.object(self.duel, "_wait_for_area_ready", return_value=True) as ready,
                ):
                    self.duel._select_next_area(area, 3)

                x, y = mouse.moveTo.call_args.args
                self.assertAlmostEqual(x, 550, delta=4)
                self.assertAlmostEqual(y, 460, delta=4)
                self.assertEqual(mouse.method_calls, [
                    mock.call.moveTo(x, y), mock.call.scroll(self.duel.AREA_SCROLL_UP),
                ])
                self.click.assert_called_once()
                clicked = self.click.call_args.args[0]
                self.assertAlmostEqual(clicked.x, 550, delta=5)
                self.assertAlmostEqual(clicked.y, 330, delta=5)
                ready.assert_called_once()

    @mock.patch.object(DuelistRoadDuel, "AREA_SWITCH_RETRIES", 2)
    @mock.patch.object(DuelistRoadArea, "detect_area_menu")
    def test_unrecognized_next_area_never_clicks_back(self, detect_menu):
        self.read_frame.return_value = self.frame()
        detect_menu.return_value = DuelistRoadArea.AreaMenu(mock.sentinel.back)

        with self.assertRaisesRegex(RuntimeError, "未能确认下一区域"):
            self.duel._select_next_area(mock.sentinel.current_area, 3)

        self.assertEqual(detect_menu.call_count, 2)
        self.click.assert_not_called()
        self.assertFalse(self.runtime_context.duel_success_flag)

    @mock.patch.object(DuelistRoadDuel, "AFTER_DUEL_RETRIES", 2)
    def test_after_duel_fails_after_bounded_wait(self):
        empty_frame = self.frame()
        self.read_frame.return_value = empty_frame
        self.runtime_context.end_duel_loc = None

        self.duel.after_duel()

        self.assertEqual(empty_frame.find_start.call_count, 2)
        retry_call = mock.call(CommonConstants.retry_img)
        self.assertEqual(empty_frame.find.call_args_list.count(retry_call), 2)
        self.assertEqual(self.sleep.call_count, 2)
        self.click.assert_not_called()
        self.assertFalse(self.runtime_context.duel_success_flag)

    def test_finish_preserves_failed_round(self):
        self.runtime_context.duel_success_flag = False
        self.runtime_context.duel_loc = SimpleNamespace(x=1, y=1)

        self.duel.finish()

        self.assertFalse(self.runtime_context.duel_success_flag)
        self.assertIsNone(self.runtime_context.duel_loc)


class DuelistRoadGUITest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.config_path = Path(directory) / "config.txt"
        self.gui = YugiohGUI.__new__(YugiohGUI)
        self.gui.config = Config(self.config_path)
        self.gui.runtime_context = SimpleNamespace()
        self.gui.stop_flag = False
        self.gui.master = mock.Mock()
        self.gui._set_task_buttons = mock.Mock()
        self.gui.duel_thread = None
        self.gui.duel_type = mock.Mock()
        self.gui.duel_type.get.return_value = "duelist_road"
        self.gui.duel_times = mock.Mock()
        self.gui.duel_times.get.return_value = "2"
        self.gui.duelist_road_switch_area = mock.Mock()
        self.gui.duelist_road_switch_area.get.return_value = True
        self.gui.duelist_road_laps_before_switch = mock.Mock()
        self.gui.duelist_road_laps_before_switch.get.return_value = "4"

    @mock.patch("gui.YugiohGUI.threading.Thread")
    def test_run_duel_dispatches_duelist_road_worker(self, thread):
        self.gui.run_duel()

        loaded = Config(self.config_path)
        self.assertTrue(loaded.duelist_road_switch_area)
        self.assertEqual(loaded.duelist_road_laps_before_switch, 4)
        thread.assert_called_once_with(
            target=self.gui._run_worker,
            args=(self.gui.worker_duelist_road, "决斗者之路", 2, self.gui.task_control),
        )
        thread.return_value.start.assert_called_once_with()

    @mock.patch("gui.YugiohGUI.messagebox.showerror")
    @mock.patch("gui.YugiohGUI.threading.Thread")
    def test_invalid_laps_prevent_start_only_when_enabled(self, thread, show_error):
        self.gui.duelist_road_laps_before_switch.get.return_value = "1.5"

        self.gui.run_duel()

        thread.assert_not_called()
        show_error.assert_called_once()
        self.assertFalse(self.config_path.exists())

        self.gui.duelist_road_switch_area.get.return_value = False
        self.gui.run_duel()

        loaded = Config(self.config_path)
        self.assertFalse(loaded.duelist_road_switch_area)
        self.assertEqual(loaded.duelist_road_laps_before_switch, 2)
        thread.return_value.start.assert_called_once_with()

    @mock.patch("gui.YugiohGUI.DuelistRoadDuel")
    def test_worker_runs_duelist_road_for_configured_times(self, duelist_road_type):
        duelist_road_type.return_value.insufficient_keys = False
        self.gui.worker_duelist_road("决斗者之路", 3)

        duelist_road_type.assert_called_once_with(
            self.gui.config, self.gui.runtime_context
        )
        self.assertEqual(duelist_road_type.return_value.duel.call_count, 3)

    @mock.patch("gui.YugiohGUI.DuelistRoadDuel")
    def test_worker_does_not_start_another_round_after_keys_run_out(self, duelist_road_type):
        duelist_road = duelist_road_type.return_value
        duelist_road.insufficient_keys = True

        self.gui.worker_duelist_road("决斗者之路", 10000)

        duelist_road.duel.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
