"""Real pixels from both failure states, not mocked template matches."""

import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = np = None

from util.MapPageDetector import detect_map_page  # noqa: E402


@unittest.skipIf(cv2 is None, "Run vision tests with the project's .venv Python")
class RealMapVisionTest(unittest.TestCase):
    def read(self, name):
        path = PROJECT_ROOT / "tests/fixtures" / name
        frame = cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
        self.assertIsNotNone(frame)
        return frame

    def test_real_home_and_world_at_remote_and_native_dpi(self):
        for mode in ("home", "world"):
            for suffix in (".jpg", "_runtime.png"):
                with self.subTest(mode=mode, suffix=suffix):
                    observation = detect_map_page(self.read(f"map_{mode}{suffix}"))
                    self.assertEqual(observation.mode, mode, observation.summary)
                    self.assertGreaterEqual(observation.stage_score, 0.85)
                    self.assertIsNotNone(observation.toggle)

    def test_world_badge_during_event_info_panel(self):
        observation = detect_map_page(self.read("map_world_event_info.png"))
        self.assertEqual(observation.mode, "world", observation.summary)
        self.assertGreaterEqual(observation.stage_score, 0.85)
        self.assertLess(observation.world_score, 0.80)
        self.assertGreaterEqual(observation.world_score - observation.home_score, 0.15)

    def test_clear_stage_and_distinct_badge_recover_below_normal_threshold(self):
        for mode in ("home", "world"):
            with self.subTest(mode=mode):
                frame = self.read(f"map_{mode}_runtime.png")
                badge = frame[959:1029, 896:1046]
                badge[:] = cv2.GaussianBlur(badge, (0, 0), 2.4)
                observation = detect_map_page(frame)
                self.assertEqual(observation.mode, mode, observation.summary)
                self.assertLess(getattr(observation, f"{mode}_score"), 0.70)
                self.assertEqual(observation.toggle, (971, 994))

    def test_deck_review_native_and_scaled_cancel_with_origin(self):
        frame = self.read("deck_review_native.png")
        for scale in (0.6, 0.75, 1.0, 1.25, 1.5):
            with self.subTest(scale=scale):
                result = detect_map_page(cv2.resize(frame, None, fx=scale, fy=scale), origin=(-100, 50))
                self.assertEqual(result.overlay, "deck_review", result.summary)
                self.assertIsNone(result.mode)
                self.assertIsNone(result.toggle)
                self.assertIsNotNone(result.overlay_action)
                self.assertAlmostEqual(result.overlay_action.x, 289.5 * scale - 100, delta=2)
                self.assertAlmostEqual(result.overlay_action.y, 610.5 * scale + 50, delta=2)

    def test_deck_review_needs_specific_question_and_own_undimmed_cancel(self):
        original = self.read("deck_review_native.png")
        missing_title = original.copy()
        missing_title[527:556, 299:540] = 0
        result = detect_map_page(missing_title)
        self.assertIsNone(result.overlay_action)
        self.assertNotEqual(result.overlay, "deck_review")
        for variant in ("missing", "shifted", "dimmed"):
            with self.subTest(variant=variant):
                frame = original.copy()
                frame[572:649, 165:414] = 0
                if variant == "shifted":
                    frame[572:649, 800:1049] = original[572:649, 165:414]
                if variant == "dimmed":
                    frame = (original * 0.35).astype(np.uint8)
                result = detect_map_page(frame)
                self.assertEqual(result.overlay, "deck_review")
                self.assertIsNone(result.overlay_action)
                self.assertIsNone(result.toggle)

    def test_deck_review_blocks_visible_background_auto_duel(self):
        frame = self.read("deck_review_native.png")
        path = PROJECT_ROOT / "img/guojifu/duel/duel logos/auto duel 01.png"
        button = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1)
        h, w = button.shape[:2]
        frame[1000:1000 + h, 500:500 + w] = button
        self.assertEqual(detect_map_page(frame).overlay, "deck_review")

    def test_network_retry_still_has_priority_over_deck_review(self):
        frame = self.read("deck_review_native.png")
        path = PROJECT_ROOT / "img/guojifu/common/map_mode/network_retry.png"
        button = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1)
        h, w = button.shape[:2]
        frame[200:200 + h, 800:800 + w] = button
        self.assertEqual(detect_map_page(frame).overlay, "network_retry")

    def test_old_home_template_reproduces_original_failure(self):
        frame = self.read("map_home_runtime.png")
        old = cv2.imread(str(PROJECT_ROOT / "img/guojifu/common/home.png"))
        score = cv2.minMaxLoc(cv2.matchTemplate(frame, old, cv2.TM_CCOEFF_NORMED))[1]
        self.assertLess(score, 0.9)
        self.assertEqual(detect_map_page(frame).mode, "home")

    def test_interrupted_dialogue_native_and_scaled_with_desktop_origin(self):
        frame = self.read("interrupted_dialogue_native.png")
        for scale in (0.6, 0.75, 1.0, 1.25, 1.5):
            with self.subTest(scale=scale):
                result = detect_map_page(cv2.resize(frame, None, fx=scale, fy=scale), origin=(-100, 50))
                self.assertEqual(result.overlay, "dialogue", result.summary)
                self.assertIsNotNone(result.overlay_action)
                self.assertAlmostEqual(result.overlay_action.x, 830 * scale - 100, delta=2)
                self.assertAlmostEqual(result.overlay_action.y, 1090.5 * scale + 50, delta=2)
                self.assertIsNone(result.mode)
                self.assertIsNone(result.toggle)

    def test_dialogue_triangle_without_name_bar_is_not_a_click_target(self):
        frame = self.read("interrupted_dialogue_native.png")
        frame[835:890, 40:866] = 0
        result = detect_map_page(frame)
        self.assertIsNone(result.overlay_action)
        self.assertIsNone(result.toggle)

    def test_dialogue_bar_without_its_arrow_waits_without_click(self):
        frame = self.read("interrupted_dialogue_native.png")
        frame[1055:1125, 795:865] = 0
        result = detect_map_page(frame)
        self.assertEqual(result.overlay, "dialogue")
        self.assertIsNone(result.overlay_action)
        self.assertIsNone(result.toggle)

    def test_dialogue_arrow_outside_owning_panel_does_not_authorize_click(self):
        frame = self.read("interrupted_dialogue_native.png")
        arrow = frame[1066:1115, 814:846].copy()
        frame[1055:1125, 795:865] = 0
        frame[1066:1115, 1150:1182] = arrow
        result = detect_map_page(frame)
        self.assertEqual(result.overlay, "dialogue")
        self.assertIsNone(result.overlay_action)

    def test_dimmed_dialogue_does_not_authorize_background_input(self):
        frame = (self.read("interrupted_dialogue_native.png") * 0.35).astype(np.uint8)
        result = detect_map_page(frame)
        self.assertIsNone(result.overlay_action)
        self.assertIsNone(result.toggle)

    def test_only_auto_duel_labels_in_lower_button_band_resume_a_duel(self):
        logos = PROJECT_ROOT / "img/guojifu/duel/duel logos"
        for name, y, expected in (("auto duel 01.png", 1000, "duel_prompt"),
                                  ("auto duel 01.png", 400, None), ("duel 03.png", 1000, None)):
            with self.subTest(name=name, y=y):
                frame = np.zeros((1130, 1417, 3), dtype=np.uint8)
                button = cv2.imdecode(np.frombuffer((logos / name).read_bytes(), np.uint8), 1)
                h, w = button.shape[:2]
                frame[y:y + h, 500:500 + w] = button
                result = detect_map_page(frame, origin=(10, -20))
                self.assertEqual(result.overlay, expected)
                if expected:
                    self.assertAlmostEqual(result.overlay_action.x, 500 + w / 2 + 10, delta=1)
                    self.assertAlmostEqual(result.overlay_action.y, y + h / 2 - 20, delta=1)

    def test_ordinary_portal_and_reward_pages_do_not_resume_a_duel(self):
        for name in ("portal_ready_native.png", "portal_reward_false_duel_native.png"):
            with self.subTest(name=name):
                self.assertNotEqual(detect_map_page(self.read(name)).overlay, "duel_prompt")

    def test_final_auto_option_takes_priority_over_remaining_dialogue(self):
        frame = self.read("interrupted_dialogue_native.png")
        path = PROJECT_ROOT / "img/guojifu/duel/duel logos/auto duel 01.png"
        button = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1)
        h, w = button.shape[:2]
        frame[1000:1000 + h, 1050:1050 + w] = button
        result = detect_map_page(frame)
        self.assertEqual(result.overlay, "duel_prompt")
        self.assertAlmostEqual(result.overlay_action.x, 1050 + w / 2, delta=1)

    def test_reported_network_retry_at_native_and_scaled_dpi(self):
        frame = self.read("network_retry_native.png")
        for scale in (0.6, 0.75, 1.0, 1.25, 1.5):
            with self.subTest(scale=scale):
                result = detect_map_page(
                    cv2.resize(frame, None, fx=scale, fy=scale), origin=(-300, 80)
                )
                self.assertEqual(result.overlay, "network_retry", result.summary)
                self.assertGreaterEqual(result.overlay_score, 0.90)
                self.assertAlmostEqual(result.overlay_action.x, 660.5 * scale - 300, delta=2)
                self.assertAlmostEqual(result.overlay_action.y, 643 * scale + 80, delta=2)
                self.assertIsNone(result.mode)
                self.assertIsNone(result.toggle)

    def test_network_retry_during_world_selector_open_is_not_a_ready_menu(self):
        frame = self.read("network_retry_world_selector_native.png")
        for scale in (0.6, 0.75, 1.0, 1.25, 1.5):
            with self.subTest(scale=scale):
                result = detect_map_page(
                    cv2.resize(frame, None, fx=scale, fy=scale), origin=(-300, 80)
                )
                self.assertEqual(result.overlay, "network_retry", result.summary)
                self.assertGreaterEqual(result.overlay_score, 0.90)
                self.assertAlmostEqual(result.overlay_action.x, 674 * scale - 300, delta=2)
                self.assertAlmostEqual(result.overlay_action.y, 621 * scale + 80, delta=2)
                self.assertIsNone(result.mode)
                self.assertIsNone(result.toggle)

    def test_restart_alone_never_authorizes_network_retry(self):
        frame = self.read("network_retry_native.png")
        frame[595:695, 530:800] = 0
        result = detect_map_page(frame)
        self.assertIsNone(result.overlay)
        self.assertIsNone(result.overlay_action)

    def test_retry_text_alone_does_not_authorize_network_retry(self):
        frame = self.read("network_retry_native.png")
        text = frame[618:664, 610:704].copy()
        frame[595:695, 530:800] = 0
        frame[618:664, 610:704] = text
        result = detect_map_page(frame)
        self.assertIsNone(result.overlay)
        self.assertIsNone(result.overlay_action)

    def test_gift_popup_at_native_remote_and_scaled_dpi(self):
        for name, center in (("key_reward_native.png", (408, 704)),
                             ("key_reward_remote.jpg", (306, 400))):
            for scale in (0.75, 1.0, 1.25, 1.5):
                with self.subTest(name=name, scale=scale):
                    frame = cv2.resize(self.read(name), None, fx=scale, fy=scale)
                    result = detect_map_page(frame, origin=(-50, 100))
                    self.assertEqual(result.overlay, "gift_received")
                    self.assertIsNone(result.mode)
                    self.assertIsNone(result.toggle)
                    self.assertIsNotNone(result.overlay_action)
                    self.assertAlmostEqual(result.overlay_action.x, center[0] * scale - 50, delta=2)
                    self.assertAlmostEqual(result.overlay_action.y, center[1] * scale + 100, delta=2)

    def test_gift_button_without_title_does_not_authorize_click(self):
        frame = self.read("key_reward_native.png")
        frame[442:535, 290:520] = 0
        result = detect_map_page(frame)
        self.assertIsNone(result.overlay)
        self.assertIsNone(result.overlay_action)
        self.assertIsNone(result.toggle)

    def test_event_reward_native_and_scaled_with_desktop_origin(self):
        for scale in (0.6, 0.75, 1.0, 1.25, 1.5):
            with self.subTest(scale=scale):
                frame = cv2.resize(self.read("event_reward_native.png"), None, fx=scale, fy=scale)
                result = detect_map_page(frame, origin=(-120, 70))
                self.assertEqual(result.overlay, "gift_received", result.summary)
                self.assertIsNone(result.mode)
                self.assertIsNone(result.toggle)
                self.assertIsNotNone(result.overlay_action)
                self.assertAlmostEqual(result.overlay_action.x, 486 * scale - 120, delta=2)
                self.assertAlmostEqual(result.overlay_action.y, 720.5 * scale + 70, delta=2)

    def test_event_reward_requires_its_title_and_own_button(self):
        for missing in ("title", "button", "misplaced", "dimmed"):
            with self.subTest(missing=missing):
                frame = self.read("event_reward_native.png")
                if missing == "title":
                    frame[400:450, 210:760] = 0
                elif missing == "dimmed":
                    frame = (frame * 0.35).astype(np.uint8)
                else:
                    button = frame[680:760, 360:610].copy()
                    frame[680:760, 350:620] = 0
                    if missing == "misplaced":
                        frame[680:760, 950:1200] = button
                result = detect_map_page(frame)
                self.assertIsNone(result.overlay_action)
                self.assertIsNone(result.toggle)

    def test_gift_claim_failure_native_and_scaled_with_desktop_origin(self):
        frame = self.read("gift_claim_failed_native.png")
        for scale in (0.6, 0.75, 1.0, 1.25, 1.5):
            with self.subTest(scale=scale):
                scaled = cv2.resize(frame, None, fx=scale, fy=scale)
                result = detect_map_page(scaled, origin=(-120, 70))
                self.assertEqual(result.overlay, "gift_received", result.summary)
                self.assertIsNone(result.mode)
                self.assertIsNone(result.toggle)
                self.assertIsNotNone(result.overlay_action)
                self.assertAlmostEqual(result.overlay_action.x, 441 * scale - 120, delta=2)
                self.assertAlmostEqual(result.overlay_action.y, 680.5 * scale + 70, delta=2)

    def test_gift_claim_failure_requires_its_header_and_own_button(self):
        for missing in ("header", "button", "misplaced", "dimmed"):
            with self.subTest(missing=missing):
                frame = self.read("gift_claim_failed_native.png")
                if missing == "header":
                    frame[346:443, 190:690] = 0
                elif missing == "dimmed":
                    frame = (frame * 0.35).astype(np.uint8)
                else:
                    button = frame[640:725, 310:570].copy()
                    frame[640:725, 310:570] = 0
                    if missing == "misplaced":
                        frame[640:725, 950:1210] = button
                result = detect_map_page(frame)
                if missing != "header":
                    self.assertEqual(result.overlay, "gift_received", result.summary)
                else:
                    self.assertIsNone(result.overlay)
                self.assertIsNone(result.overlay_action)
                self.assertIsNone(result.toggle)

    def test_gift_claim_failure_is_closed_before_switching_to_world(self):
        from types import SimpleNamespace
        from unittest import mock
        from duel_module.BaseDuel import BaseDuel

        frames = [detect_map_page(self.read(name)) for name in (
            "gift_claim_failed_native.png", "map_home_runtime.png", "map_world_runtime.png",
        )]
        gift, home, _ = frames
        self.assertIsNotNone(gift.overlay_action)
        self.assertIsNotNone(home.toggle)
        context = SimpleNamespace(duel_success_flag=True)
        bot = BaseDuel(None, context)
        with mock.patch.object(bot, "_dismiss_appearance_popup"), \
                mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page",
                           side_effect=frames) as read, \
                mock.patch("duel_module.BaseDuel.ClickUtils.click_by_location", return_value=True) as click, \
                mock.patch("duel_module.BaseDuel.task_sleep"):
            bot._ensure_map_page("world")
        self.assertEqual(click.call_args_list, [mock.call(gift.overlay_action), mock.call(home.toggle)])
        self.assertEqual(read.call_count, 3)
        self.assertTrue(context.duel_success_flag)

    def test_event_reward_is_confirmed_and_world_rechecked_before_recovery_returns(self):
        from types import SimpleNamespace
        from unittest import mock
        from duel_module.BaseDuel import BaseDuel
        from util.MapPageDetector import MapPageObservation

        reward = detect_map_page(self.read("event_reward_native.png"))
        self.assertEqual(reward.overlay, "gift_received")
        context = SimpleNamespace(duel_success_flag=True)
        bot = BaseDuel(None, context)
        with mock.patch.object(bot, "_dismiss_appearance_popup"), \
                mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page",
                           side_effect=[reward, reward, MapPageObservation(mode="world")]) as read, \
                mock.patch("duel_module.BaseDuel.ClickUtils.click_by_location", return_value=True) as click, \
                mock.patch("duel_module.BaseDuel.task_sleep"):
            bot._ensure_map_page("world")
        self.assertEqual(click.call_args_list, [mock.call(reward.overlay_action)] * 2)
        self.assertEqual(read.call_count, 3)
        self.assertTrue(context.duel_success_flag)

    def test_gift_title_without_button_does_not_authorize_click(self):
        frame = self.read("key_reward_native.png")
        button = frame[669:738, 287:529].copy()
        frame[650:750, 270:560] = 0
        frame[669:738, 800:1042] = button
        result = detect_map_page(frame)
        self.assertEqual(result.overlay, "gift_received")
        self.assertIsNone(result.overlay_action)
        self.assertIsNone(result.toggle)

    def test_scaled_real_frames(self):
        for mode in ("home", "world"):
            for suffix in (".jpg", "_runtime.png"):
                frame = self.read(f"map_{mode}{suffix}")
                for scale in ((0.75, 1.25, 1.5) if suffix.endswith("png") else (1.25, 1.5)):
                    with self.subTest(mode=mode, suffix=suffix, scale=scale):
                        resized = cv2.resize(frame, None, fx=scale, fy=scale)
                        result = detect_map_page(resized)
                        self.assertEqual(result.mode, mode, result.summary)

    def test_unreadably_small_badge_is_not_guessed(self):
        for mode in ("home", "world"):
            frame = cv2.resize(self.read(f"map_{mode}.jpg"), None, fx=0.75, fy=0.75)
            self.assertIsNone(detect_map_page(frame).mode)

    def test_native_toggle_matches_proven_legacy_stage_offset(self):
        for mode in ("home", "world"):
            frame = self.read(f"map_{mode}_runtime.png")
            result = detect_map_page(frame, origin=(-449, 176))
            self.assertEqual(result.mode, mode)
            self.assertEqual(result.toggle, (522, 1170))

    def test_missing_stage_marker_does_not_authorize_click(self):
        frame = self.read("map_home_runtime.png")
        frame[950:990, 810:870] = 0
        result = detect_map_page(frame)
        self.assertIsNone(result.mode)
        self.assertIsNone(result.toggle)

    def test_label_outside_badge_region_does_not_authorize_click(self):
        frame = self.read("map_home_runtime.png")
        label = frame[983:1007, 938:1005].copy()
        frame[976:1020, 915:1040] = 0
        frame[700:724, 1400:1467] = label
        result = detect_map_page(frame)
        self.assertIsNone(result.mode)
        self.assertIsNone(result.toggle)

    def test_dimmed_modal_background_is_not_a_ready_map(self):
        frame = self.read("map_home_runtime.png")
        result = detect_map_page((frame * 0.35).astype(np.uint8))
        self.assertIsNone(result.mode)
        self.assertIsNone(result.toggle)

    def test_blank_window_does_not_match_constant_glyph_mask(self):
        for value in (0, 255):
            result = detect_map_page(np.full((648, 849, 3), value, dtype=np.uint8))
            self.assertIsNone(result.mode)
            self.assertIsNone(result.toggle)

    def test_invalid_capture_is_an_error(self):
        with self.assertRaises(ValueError):
            detect_map_page(None)

    def test_reported_world_selector_is_known_overlay_not_wrong_map(self):
        frame = self.read("map_world_selector.png")
        for scale in (1.0, 1.25):
            with self.subTest(scale=scale):
                result = detect_map_page(cv2.resize(frame, None, fx=scale, fy=scale))
                self.assertEqual(result.overlay, "world_selector", result.summary)
                self.assertGreaterEqual(result.overlay_score, 0.82)
                self.assertIsNone(result.mode)
                self.assertIsNone(result.toggle)


    def test_gx_selector_native_and_scaled_with_origin(self):
        frame = self.read("world_selector_gx_native.png")
        for scale in (0.6, 0.75, 1.0, 1.25, 1.5):
            with self.subTest(scale=scale):
                result = detect_map_page(cv2.resize(frame, None, fx=scale, fy=scale),
                                         origin=(-300, 80))
                self.assertEqual(result.overlay, "world_selector", result.summary)
                self.assertGreaterEqual(result.overlay_score, 0.82)
                self.assertIsNone(result.mode)
                self.assertIsNone(result.toggle)

    def test_selector_survives_missing_top_two_rows(self):
        for name, bounds in (("map_world_selector.png", (340, 505, 350, 530)),
                             ("world_selector_gx_native.png", (310, 480, 680, 860)),
                             ("world_selector_second_selected_native.png", (350, 520, 680, 860))):
            with self.subTest(name=name):
                frame = self.read(name)
                top, bottom, left, right = bounds
                frame[top:bottom, left:right] = 0
                result = detect_map_page(frame)
                self.assertEqual(result.overlay, "world_selector", result.summary)
                self.assertIsNone(result.mode)
                self.assertIsNone(result.toggle)

    def test_second_selected_selector_native_and_scaled_with_origin(self):
        frame = self.read("world_selector_second_selected_native.png")
        for scale in (0.6, 0.75, 1.0, 1.25, 1.5):
            with self.subTest(scale=scale):
                result = detect_map_page(cv2.resize(frame, None, fx=scale, fy=scale),
                                         origin=(-300, 80))
                self.assertEqual(result.overlay, "world_selector", result.summary)
                self.assertIsNone(result.mode)
                self.assertIsNone(result.toggle)

    def test_selector_takes_priority_over_visible_world_hud(self):
        frame = self.read("map_world_runtime.png")
        selector = self.read("world_selector_gx_native.png")
        frame[300:500, 350:550] = selector[300:500, 680:880]
        result = detect_map_page(frame)
        self.assertEqual(result.overlay, "world_selector", result.summary)
        self.assertIsNone(result.mode)
        self.assertIsNone(result.toggle)

    def test_gx_selector_observation_allows_candidate_scan_without_reopening(self):
        from types import SimpleNamespace
        from unittest import mock
        from duel_module.PasserDuelV2 import PasserDuelV2

        observation = detect_map_page(self.read("world_selector_gx_native.png"))
        bot = PasserDuelV2.__new__(PasserDuelV2)
        bot.runtime_context = SimpleNamespace(duel_success_flag=True)
        bot._dismiss_appearance_popup = mock.Mock()
        bot._find_passer_loc = mock.Mock(return_value=(900, 700))
        with mock.patch("duel_module.PasserDuelV2.MapPageDetector.read_map_page",
                        return_value=observation) as read, \
                mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location") as click, \
                mock.patch("duel_module.PasserDuelV2.task_sleep"):
            self.assertEqual(bot._find_passer_in_world_selector(), (900, 700))
        read.assert_called_once_with()
        bot._find_passer_loc.assert_called_once_with(())
        click.assert_not_called()
        self.assertTrue(bot.runtime_context.duel_success_flag)

    def test_network_retry_still_blocks_gx_selector_candidates(self):
        frame = self.read("world_selector_gx_native.png")
        path = PROJECT_ROOT / "img/guojifu/common/map_mode/network_retry.png"
        retry = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1)
        h, w = retry.shape[:2]
        frame[100:100 + h, 900:900 + w] = retry
        result = detect_map_page(frame)
        self.assertEqual(result.overlay, "network_retry")
        self.assertIsNone(result.toggle)

    def test_one_remaining_menu_world_does_not_confirm_selector(self):
        for name, column, row in (("map_world_selector.png", (350, 530), (340, 425)),
                                  ("world_selector_gx_native.png", (680, 860), (310, 395))):
            with self.subTest(name=name):
                frame = self.read(name)
                left, right = column
                top, bottom = row
                single = frame[top:bottom, left:right].copy()
                frame[:, left:right] = 0
                frame[top:bottom, left:right] = single
                self.assertNotEqual(detect_map_page(frame).overlay, "world_selector")

    def test_dimmed_selector_is_not_safe_to_dismiss(self):
        frame = self.read("map_world_selector.png")
        self.assertIsNone(detect_map_page((frame * 0.35).astype(np.uint8)).overlay)


if __name__ == "__main__":
    unittest.main()
