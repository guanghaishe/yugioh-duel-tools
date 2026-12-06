import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from constant import CommonConstants, RescueDuelConstants  # noqa: E402
from duel_module.RescueDuel import RescueDuel, prepare_clear_copy  # noqa: E402
from duel_module.SpecialEventDuel import SpecialEventDuel  # noqa: E402
from util import RescueDuelEntry as entry  # noqa: E402
from util.TaskControl import TaskCancelled, TaskControl, task_scope  # noqa: E402


PAGE = entry.Observation(owner=True, activity_clear=True, upper=entry.Point(441, 616))
DIALOGUE = entry.Observation(dialogue=True)
READY = entry.Observation(ready=entry.Point(440, 900))
SUPPORT = entry.Observation(owner=True, support_items=True, close=entry.Point(402, 694))
NO_BOSS = entry.Observation(owner=True, activity_clear=True, summon=entry.Point(440, 600))
PERMIT = entry.Observation(support_items=True, close=entry.Point(402, 720),
                           permit_use=entry.Point(464, 642))
APPEARED = entry.Observation(appeared=entry.Point(440, 500))


class RescueSelectionTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        self.duel = RescueDuel(None, self.context)
        self.observe = mock.patch.object(entry, "_observe", return_value=PAGE).start()
        self.click = mock.patch.object(entry.ClickUtils.pyautogui, "click").start()
        mock.patch.object(entry, "task_sleep").start()
        self.addCleanup(mock.patch.stopall)

    def test_lower_probe_enters_dialogue_without_upper_click(self):
        self.observe.side_effect = [PAGE, PAGE, DIALOGUE]

        self.assertTrue(entry.select_rescue_entry(self.duel))

        self.assertEqual(self.click.call_args.args, (441, 706))
        self.click.assert_called_once()
        self.assertIsNone(self.context.duel_loc)

    def test_lower_probe_hands_ready_option_to_base_preparation(self):
        self.observe.side_effect = [PAGE, PAGE, READY]
        entry.select_rescue_entry(self.duel)
        self.assertEqual(self.context.duel_loc, entry.Point(440, 900))
        self.click.assert_called_once()

    def test_confirmed_same_page_allows_one_fresh_upper_fallback(self):
        moved = entry.Observation(owner=True, activity_clear=True, upper=entry.Point(500, 700))
        self.observe.side_effect = [PAGE, PAGE] + [PAGE] * entry.STATE_POLLS + [moved, DIALOGUE]

        entry.select_rescue_entry(self.duel)

        self.assertEqual([call.args for call in self.click.call_args_list], [(441, 706), (500, 700)])

    def test_persistent_page_stops_after_one_probe_and_one_fallback(self):
        with self.assertRaises(entry.RescueEntryError):
            entry.select_rescue_entry(self.duel)
        self.assertEqual(self.click.call_count, 2)
        self.assertFalse(self.context.duel_success_flag)

    def test_unknown_page_after_probe_never_falls_back(self):
        self.observe.side_effect = [PAGE, PAGE] + [entry.Observation()] * entry.STATE_POLLS
        with self.assertRaises(entry.RescueEntryError):
            entry.select_rescue_entry(self.duel)
        self.click.assert_called_once()
        self.assertFalse(self.context.duel_success_flag)

    def test_background_owner_with_dialogue_is_not_accepted_as_progress(self):
        background = entry.Observation(owner=True, dialogue=True)
        self.observe.side_effect = [PAGE, PAGE] + [background] * entry.STATE_POLLS
        with self.assertRaises(entry.RescueEntryError):
            entry.select_rescue_entry(self.duel)
        self.click.assert_called_once()

    def test_capture_and_detector_errors_stop_without_click(self):
        for error in (OSError("capture"), ValueError("detector")):
            with self.subTest(error=error):
                self.context.duel_success_flag = True
                self.observe.side_effect = error
                with self.assertRaises(entry.RescueEntryError):
                    entry.select_rescue_entry(self.duel)
                self.assertFalse(self.context.duel_success_flag)
        self.click.assert_not_called()

    def test_click_failure_never_attempts_fallback(self):
        self.click.side_effect = OSError("input")
        with self.assertRaises(entry.RescueEntryError):
            entry.select_rescue_entry(self.duel)
        self.click.assert_called_once()
        self.assertFalse(self.context.duel_success_flag)

    def test_optional_absent_owner_returns_false_without_clicking(self):
        self.observe.return_value = entry.Observation()
        self.assertFalse(entry.select_rescue_entry(self.duel))
        self.click.assert_not_called()
        self.assertTrue(self.context.duel_success_flag)

    def test_present_owner_without_upper_anchor_stops(self):
        self.observe.return_value = entry.Observation(owner=True)
        with self.assertRaises(entry.RescueEntryError):
            entry.select_rescue_entry(self.duel)
        self.click.assert_not_called()

    def test_pause_crossing_capture_reobserves_coordinates(self):
        moved = entry.Observation(owner=True, activity_clear=True, upper=entry.Point(500, 700))
        self.observe.side_effect = [PAGE, moved]
        with mock.patch.object(entry, "checkpoint", side_effect=[0, 1, 1, 1, 1]):
            entry._click_entry(lower=True)
        self.assertEqual(self.observe.call_count, 2)
        self.assertEqual(self.click.call_args.args, (500, 790))

    def test_pause_between_observation_and_input_reobserves_coordinates(self):
        moved = entry.Observation(owner=True, activity_clear=True, upper=entry.Point(500, 700))
        self.observe.side_effect = [PAGE, moved]
        with mock.patch.object(entry, "checkpoint", side_effect=[0, 0, 1, 1, 1, 1]):
            entry._click_entry(lower=True)
        self.assertEqual(self.observe.call_count, 2)
        self.assertEqual(self.click.call_args.args, (500, 790))

    def test_resume_after_submitted_probe_does_not_repeat_probe(self):
        self.observe.side_effect = [PAGE, PAGE, PAGE, DIALOGUE]
        entry.select_rescue_entry(self.duel)
        self.click.assert_called_once()

    def test_stop_propagates_without_click_or_fallback(self):
        with mock.patch.object(entry, "checkpoint", side_effect=TaskCancelled):
            with self.assertRaises(TaskCancelled):
                entry.select_rescue_entry(self.duel)
        self.click.assert_not_called()

    def test_real_pause_controller_blocks_input_and_discards_old_position(self):
        control = TaskControl()
        captured = threading.Event()
        errors = []
        moved = entry.Observation(owner=True, activity_clear=True, upper=entry.Point(500, 700))

        def observe():
            if not captured.is_set():
                control.pause()
                captured.set()
                return PAGE
            return moved

        def worker():
            try:
                with task_scope(control):
                    entry._click_entry(lower=True)
            except BaseException as exc:
                errors.append(exc)

        self.observe.side_effect = observe
        thread = threading.Thread(target=worker)
        thread.start()
        try:
            self.assertTrue(captured.wait(1))
            self.assertTrue(control.paused)
            self.click.assert_not_called()
            control.resume()
            thread.join(1)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(self.click.call_args.args, (500, 790))
        finally:
            control.stop()
            thread.join(1)


class RescueSummonTest(unittest.TestCase):
    setUp = RescueSelectionTest.setUp

    def test_no_boss_summons_then_uses_existing_lower_entry_for_all_callers(self):
        for required in (False, True):
            with self.subTest(required=required):
                self.click.reset_mock()
                self.observe.side_effect = [NO_BOSS, NO_BOSS, PERMIT, APPEARED, PAGE, PAGE, READY]
                self.assertTrue(entry.select_rescue_entry(self.duel, required=required))
                self.assertEqual([call.args for call in self.click.call_args_list],
                                 [NO_BOSS.summon, PERMIT.permit_use, APPEARED.appeared, (441, 706)])
                self.assertEqual(self.context.duel_loc, READY.ready)

    def test_existing_boss_does_not_open_summon_even_if_control_is_visible(self):
        existing = entry.Observation(owner=True, activity_clear=True, upper=PAGE.upper, summon=NO_BOSS.summon)
        self.observe.side_effect = [existing, PAGE, READY]
        entry.select_rescue_entry(self.duel)
        self.assertEqual([call.args for call in self.click.call_args_list], [(441, 706)])

    def test_summon_label_without_rescue_ownership_does_not_authorize_input(self):
        self.observe.return_value = entry.Observation(summon=NO_BOSS.summon)
        self.assertFalse(entry.select_rescue_entry(self.duel))
        self.click.assert_not_called()

    def test_persistent_summon_is_bounded_and_unknown_dialog_does_not_retry(self):
        for blocked in (NO_BOSS, SUPPORT, entry.Observation(),
                        entry.Observation(support_items=True, permit_use=PERMIT.permit_use)):
            with self.subTest(blocked=blocked):
                self.click.reset_mock()
                self.observe.side_effect = [NO_BOSS, NO_BOSS] + [blocked] * (entry.STATE_POLLS * 4)
                with self.assertRaises(entry.RescueEntryError):
                    entry.select_rescue_entry(self.duel)
                expected_opens = 3 if blocked == NO_BOSS else 1
                self.assertEqual([call.args for call in self.click.call_args_list], [NO_BOSS.summon] * expected_opens)
                self.assertFalse(self.context.duel_success_flag)

    def test_persistent_permit_or_appearance_does_not_repeat_resource_input(self):
        for prefix, blocked, expected in (
                ([NO_BOSS, NO_BOSS, PERMIT], PERMIT, [NO_BOSS.summon, PERMIT.permit_use]),
                ([NO_BOSS, NO_BOSS, PERMIT, APPEARED], APPEARED,
                 [NO_BOSS.summon, PERMIT.permit_use, APPEARED.appeared])):
            with self.subTest(blocked=blocked):
                self.click.reset_mock()
                self.observe.side_effect = prefix + [blocked] * (entry.STATE_POLLS * 4)
                with self.assertRaises(entry.RescueEntryError):
                    entry.select_rescue_entry(self.duel)
                self.assertEqual([call.args for call in self.click.call_args_list], expected)

    def test_summon_input_failures_stop_without_retry_or_entry_click(self):
        for failure_index in range(3):
            with self.subTest(failure_index=failure_index):
                self.click.reset_mock()
                self.click.side_effect = [None] * failure_index + [OSError("input")]
                self.observe.side_effect = [NO_BOSS, NO_BOSS, PERMIT, APPEARED, PAGE]
                with self.assertRaises(entry.RescueEntryError):
                    entry.select_rescue_entry(self.duel)
                self.assertEqual(self.click.call_count, failure_index + 1)
                self.assertFalse(self.context.duel_success_flag)

    def test_capture_failure_after_summon_stops_without_use(self):
        self.observe.side_effect = [NO_BOSS, NO_BOSS, OSError("capture")]
        with self.assertRaises(entry.RescueEntryError):
            entry.select_rescue_entry(self.duel)
        self.assertEqual([call.args for call in self.click.call_args_list], [NO_BOSS.summon])

    def test_final_allowed_appearance_confirmation_is_observed_without_extra_input(self):
        self.observe.side_effect = ([NO_BOSS, PERMIT]
                                    + [entry.Observation()] * (entry.STATE_POLLS * 4 - 3)
                                    + [APPEARED, PAGE])
        self.assertEqual(entry._summon_own_boss(), PAGE)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [NO_BOSS.summon, PERMIT.permit_use, APPEARED.appeared])

    def test_pause_crossing_each_summon_action_reobserves_target(self):
        for prefix, old, moved, tail in (
                ([], NO_BOSS, entry.Observation(owner=True, activity_clear=True, summon=entry.Point(500, 620)), [PAGE]),
                ([NO_BOSS], PERMIT, entry.Observation(support_items=True, close=PERMIT.close,
                                                    permit_use=entry.Point(520, 660)), [PAGE]),
                ([NO_BOSS, PERMIT], APPEARED,
                 entry.Observation(appeared=entry.Point(520, 540)), [PAGE])):
            for during_capture in (True, False):
                with self.subTest(old=old, during_capture=during_capture):
                    self.click.reset_mock()
                    self.observe.side_effect = prefix + [old, moved] + tail
                    guard = [0, 1] if during_capture else [0, 0, 1]
                    generations = [0] * (3 * len(prefix)) + guard + [1] * 20
                    with mock.patch.object(entry, "checkpoint", side_effect=generations):
                        self.assertEqual(entry._summon_own_boss(), PAGE)
                    expected = moved.summon or moved.permit_use or moved.appeared
                    self.assertEqual(self.click.call_args.args, expected)
                    self.assertEqual(self.click.call_count, len(prefix) + 1)

    def test_stop_before_permit_or_after_use_does_not_repeat_input(self):
        self.observe.side_effect = [NO_BOSS, NO_BOSS, PERMIT]
        with mock.patch.object(entry, "checkpoint", side_effect=[0] * 7 + [TaskCancelled]):
            with self.assertRaises(TaskCancelled):
                entry.select_rescue_entry(self.duel)
        self.assertEqual([call.args for call in self.click.call_args_list], [NO_BOSS.summon])
        self.click.reset_mock()
        self.observe.side_effect = [NO_BOSS, NO_BOSS, PERMIT]
        with mock.patch.object(entry, "task_sleep", side_effect=[None, TaskCancelled]):
            with self.assertRaises(TaskCancelled):
                entry.select_rescue_entry(self.duel)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [NO_BOSS.summon, PERMIT.permit_use])

    def test_special_event_no_boss_uses_shared_summon_before_base_preparation(self):
        duel = SpecialEventDuel(None, self.context)
        self.observe.side_effect = [NO_BOSS, NO_BOSS, PERMIT, APPEARED, PAGE, PAGE, READY]
        with mock.patch("duel_module.SpecialEventDuel.BaseDuel.before_duel") as before, \
                mock.patch.object(duel, "_open_event_location") as generic:
            duel.before_duel()
        before.assert_called_once_with(duel)
        generic.assert_not_called()
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [NO_BOSS.summon, PERMIT.permit_use, APPEARED.appeared, (441, 706)])


class RescueSupportItemsTest(unittest.TestCase):
    setUp = RescueSelectionTest.setUp

    def test_unrelated_initial_support_popup_keeps_optional_non_rescue_flow(self):
        self.observe.return_value = entry.Observation(support_items=True, close=SUPPORT.close)
        self.assertFalse(entry.select_rescue_entry(self.duel))
        self.click.assert_not_called()
        self.assertTrue(self.context.duel_success_flag)

    def test_required_initial_popup_without_rescue_owner_stops(self):
        self.observe.return_value = entry.Observation(support_items=True, close=SUPPORT.close)
        with self.assertRaises(entry.RescueEntryError):
            entry.select_rescue_entry(self.duel, required=True)
        self.click.assert_not_called()
        self.assertFalse(self.context.duel_success_flag)

    def test_confirmed_probe_can_recover_popup_which_hides_owner(self):
        hidden_owner = entry.Observation(support_items=True, close=SUPPORT.close)
        self.observe.side_effect = [PAGE, PAGE, hidden_owner, hidden_owner, READY]
        self.assertTrue(entry.select_rescue_entry(self.duel))
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [(441, 706), SUPPORT.close])

    def test_direct_close_cannot_claim_generic_popup_without_rescue_scope(self):
        self.observe.return_value = entry.Observation(support_items=True, close=SUPPORT.close)
        with self.assertRaises(entry.RescueEntryError):
            entry._close_support_items()
        self.click.assert_not_called()

    def test_lower_popup_closes_once_then_uses_fresh_upper_without_spending(self):
        moved = entry.Observation(owner=True, activity_clear=True, upper=entry.Point(500, 700))
        self.observe.side_effect = [PAGE, PAGE, SUPPORT, SUPPORT] + [PAGE] * entry.STATE_POLLS + [moved, READY]
        self.assertTrue(entry.select_rescue_entry(self.duel))
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [(441, 706), (402, 694), (500, 700)])
        self.assertEqual(self.context.duel_loc, READY.ready)

    def test_initial_popup_is_recovered_for_optional_and_required_selection(self):
        for required in (False, True):
            with self.subTest(required=required):
                self.click.reset_mock()
                self.observe.side_effect = [SUPPORT, SUPPORT] + [PAGE] * entry.STATE_POLLS + [PAGE, DIALOGUE]
                self.assertTrue(entry.select_rescue_entry(self.duel, required=required))
                self.assertEqual([call.args for call in self.click.call_args_list],
                                 [(402, 694), (441, 616)])

    def test_header_only_popup_never_clicks_background_or_falls_back(self):
        self.observe.return_value = entry.Observation(support_items=True, owner=True, upper=PAGE.upper)
        with self.assertRaises(entry.RescueEntryError):
            entry.select_rescue_entry(self.duel)
        self.click.assert_not_called()
        self.assertEqual(self.observe.call_count, 1 + entry.STATE_POLLS)
        self.assertFalse(self.context.duel_success_flag)

    def test_persistent_or_unknown_after_close_never_falls_back(self):
        for after in (SUPPORT, entry.Observation()):
            with self.subTest(after=after):
                self.click.reset_mock()
                self.observe.side_effect = [SUPPORT, SUPPORT] + [after] * entry.STATE_POLLS
                with self.assertRaises(entry.RescueEntryError):
                    entry.select_rescue_entry(self.duel)
                self.click.assert_called_once()
                self.assertEqual(self.click.call_args.args, SUPPORT.close)

    def test_ordinary_fallback_reopening_popup_stops_without_another_close(self):
        self.observe.side_effect = [SUPPORT, SUPPORT] + [PAGE] * entry.STATE_POLLS + [PAGE, SUPPORT]
        with self.assertRaises(entry.RescueEntryError):
            entry.select_rescue_entry(self.duel)
        self.assertEqual([call.args for call in self.click.call_args_list], [(402, 694), (441, 616)])

    def test_popup_appearing_at_upper_input_guard_is_not_clicked_through(self):
        self.observe.side_effect = [SUPPORT, SUPPORT] + [PAGE] * entry.STATE_POLLS + [SUPPORT]
        with self.assertRaises(entry.RescueEntryError):
            entry.select_rescue_entry(self.duel)
        self.click.assert_called_once()

    def test_close_capture_or_input_failures_stop(self):
        for error_at in (1, 2, 3):
            with self.subTest(error_at=error_at):
                self.click.reset_mock()
                self.click.side_effect = OSError("close input") if error_at == 2 else None
                self.observe.side_effect = ([SUPPORT, OSError("close capture")] if error_at == 1
                                            else [SUPPORT, SUPPORT, OSError("post-close capture")])
                with self.assertRaises(entry.RescueEntryError):
                    entry.select_rescue_entry(self.duel)
                self.assertEqual(self.click.call_count, 0 if error_at == 1 else 1)
                self.assertFalse(self.context.duel_success_flag)

    def test_close_target_reobserved_when_pause_crosses_capture_or_input_guard(self):
        moved = entry.Observation(owner=True, support_items=True, close=entry.Point(450, 750))
        for generations in ([0, 1, 1, 1, 1, 1, 1], [0, 0, 1, 1, 1, 1, 1, 1]):
            with self.subTest(generations=generations):
                self.click.reset_mock()
                self.observe.side_effect = [SUPPORT, moved, DIALOGUE]
                with mock.patch.object(entry, "checkpoint", side_effect=generations):
                    self.assertEqual(entry._close_support_items(), DIALOGUE)
                self.assertEqual(self.click.call_args.args, moved.close)
                self.click.assert_called_once()

    def test_stop_before_close_or_during_post_close_wait_propagates(self):
        self.observe.return_value = SUPPORT
        with mock.patch.object(entry, "checkpoint", side_effect=[0, 0, 0, 0, TaskCancelled]):
            with self.assertRaises(TaskCancelled):
                entry.select_rescue_entry(self.duel)
        self.click.assert_not_called()
        with mock.patch.object(entry, "task_sleep", side_effect=TaskCancelled):
            with self.assertRaises(TaskCancelled):
                entry.select_rescue_entry(self.duel)
        self.click.assert_called_once()

    def test_progress_after_close_needs_no_fallback(self):
        self.observe.side_effect = [SUPPORT, SUPPORT, READY]
        self.assertTrue(entry.select_rescue_entry(self.duel))
        self.click.assert_called_once()

    def test_partial_popup_waits_for_verified_close(self):
        self.observe.side_effect = [entry.Observation(support_items=True), SUPPORT, READY]
        self.assertEqual(entry._close_support_items(), READY)
        self.click.assert_called_once()

    def test_stop_from_real_pause_before_close_keeps_input_blocked(self):
        control = TaskControl()
        captured = threading.Event()
        errors = []

        def observe():
            control.pause()
            captured.set()
            return SUPPORT

        def worker():
            try:
                with task_scope(control):
                    entry._close_support_items()
            except BaseException as exc:
                errors.append(exc)

        self.observe.side_effect = observe
        thread = threading.Thread(target=worker)
        thread.start()
        try:
            self.assertTrue(captured.wait(1))
            self.click.assert_not_called()
            control.stop()
            thread.join(1)
            self.assertFalse(thread.is_alive())
            self.assertEqual(len(errors), 1)
            self.assertIsInstance(errors[0], TaskCancelled)
            self.click.assert_not_called()
        finally:
            control.stop()
            thread.join(1)

    def test_pause_after_submitted_close_does_not_repeat_it(self):
        self.observe.side_effect = [SUPPORT, SUPPORT, SUPPORT, PAGE, PAGE, PAGE, PAGE, DIALOGUE]
        with mock.patch.object(entry, "checkpoint", side_effect=([0] * 5 + [1] * 20)):
            self.assertTrue(entry.select_rescue_entry(self.duel))
        self.assertEqual([call.args for call in self.click.call_args_list], [(402, 694), (441, 616)])

    def test_special_event_initial_popup_recovers_before_generic_event_input(self):
        duel = SpecialEventDuel(None, self.context)
        self.observe.side_effect = [SUPPORT, SUPPORT] + [PAGE] * entry.STATE_POLLS + [PAGE, READY]
        with mock.patch("duel_module.SpecialEventDuel.BaseDuel.before_duel") as before, \
                mock.patch.object(duel, "_open_event_location") as generic:
            duel.before_duel()
        before.assert_called_once_with(duel)
        generic.assert_not_called()
        self.assertEqual([call.args for call in self.click.call_args_list], [(402, 694), (441, 616)])

    def test_header_cannot_claim_progress_even_with_background_ready_or_dialogue(self):
        self.assertFalse(entry.Observation(support_items=True, dialogue=True, ready=READY.ready).progressed)


class RescuePageDetectionTest(unittest.TestCase):
    @staticmethod
    def locate_template(image_path, frame):
        # Exercise actual existing template pixels on generated frames without
        # relying on a desktop screenshot or PyAutoGUI's test import stub.
        import cv2
        import numpy as np

        with Image.open(entry.PROJECT_ROOT / image_path) as image:
            needle = cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2GRAY)
        haystack = cv2.cvtColor(np.asarray(frame), cv2.COLOR_RGB2GRAY)
        if haystack.shape[0] < needle.shape[0] or haystack.shape[1] < needle.shape[1]:
            return None
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(haystack, needle, cv2.TM_CCOEFF_NORMED))
        if score < 0.9:
            return None
        return SimpleNamespace(left=x, top=y, width=needle.shape[1], height=needle.shape[0])

    def test_native_visible_section_confirms_page_without_rescue_button(self):
        with Image.open(PROJECT_ROOT / "tests/fixtures/rescue_visible_section_native.png") as frame:
            self.assertIsNone(self.locate_template(RescueDuelConstants.rescue_duel_img, frame))
            with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
                observation = entry.detect_entry(frame, origin=(37, 52))
        self.assertTrue(observation.owner)
        self.assertEqual(observation.upper, entry.Point(487, 743))
        self.assertFalse(observation.progressed)

    def test_native_visible_section_drives_one_relative_lower_probe(self):
        with Image.open(PROJECT_ROOT / "tests/fixtures/rescue_visible_section_native.png") as frame, \
                mock.patch.object(entry, "_locate", side_effect=self.locate_template):
            observation = entry.detect_entry(frame)
        context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        duel = RescueDuel(None, context)
        with mock.patch.object(entry, "_observe", side_effect=[observation, observation, DIALOGUE]), \
                mock.patch.object(entry.ClickUtils.pyautogui, "click") as click, \
                mock.patch.object(entry, "task_sleep"):
            self.assertTrue(entry.select_rescue_entry(duel, required=True))
        click.assert_called_once()
        self.assertEqual(click.call_args.args, (450, 781))

    @staticmethod
    def section_frame(*, header=True, description=(510, 976), upper=(427, 677)):
        frame = Image.new("RGB", (854, 1091))
        for image_path, position in (
                (RescueDuelConstants.rescue_section_header_img, (169, 964) if header else None),
                (RescueDuelConstants.rescue_section_description_img, description),
                (RescueDuelConstants.duel_img, upper)):
            if position is not None:
                with Image.open(PROJECT_ROOT / image_path) as image:
                    frame.paste(image, position)
        return frame

    def test_section_features_alone_or_misaligned_do_not_claim_ownership(self):
        for header, description in ((True, None), (False, (510, 976)),
                                    (True, (510, 900)), (True, (300, 976))):
            with self.subTest(header=header, description=description):
                frame = self.section_frame(header=header, description=description)
                with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
                    observation = entry.detect_entry(frame)
                self.assertFalse(observation.owner)
                self.assertFalse(observation.progressed)

    def test_section_owner_without_upper_never_accepts_lower_duel_suffix(self):
        frame = self.section_frame(upper=(427, 767))
        with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
            observation = entry.detect_entry(frame)
        self.assertTrue(observation.owner)
        self.assertIsNone(observation.upper)
        self.assertFalse(observation.progressed)
        duel = RescueDuel(None, SimpleNamespace(duel_success_flag=True, duel_loc=None))
        with mock.patch.object(entry, "_observe", return_value=observation), \
                mock.patch.object(entry.ClickUtils.pyautogui, "click") as click:
            with self.assertRaises(entry.RescueEntryError):
                entry.select_rescue_entry(duel, required=True)
        click.assert_not_called()

    def test_no_boss_requires_existing_summon_template_and_rescue_owner(self):
        frame = self.section_frame(upper=None)
        with Image.open(PROJECT_ROOT / RescueDuelConstants.appear_immediately_img) as summon:
            frame.paste(summon, (400, 600))
        with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
            observation = entry.detect_entry(frame, origin=(37, 52))
        self.assertTrue(observation.owner)
        self.assertIsNone(observation.upper)
        self.assertEqual(observation.summon, entry.Point(481, 668))
        self.assertFalse(observation.progressed)

    def test_two_row_summon_popup_matches_only_lower_use_in_summon_context(self):
        frame = self.summon_frame()
        with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
            ordinary = entry.detect_entry(frame)
            summoning = entry.detect_entry(frame, origin=(37, 52), summoning=True)
        self.assertTrue(ordinary.support_items)
        self.assertEqual(ordinary.close, entry.Point(402, 656))
        self.assertIsNone(ordinary.permit_use)
        self.assertEqual(summoning.close, entry.Point(439, 708))
        self.assertEqual(summoning.permit_use, entry.Point(501, 630))
        self.assertFalse(summoning.progressed)

    @classmethod
    def summon_frame(cls, *, lower=True, close=(359, 636), header=True):
        frame = cls.section_frame(upper=None)
        for image_path, position in (
                (RescueDuelConstants.support_items_header_img, (351, 300) if header else None),
                (CommonConstants.close_button_img, close),
                (RescueDuelConstants.high_level_summon_img, (291, 370)),
                (RescueDuelConstants.use_img, (443, 417)),  # upper high-level row
                (RescueDuelConstants.use_img, (443, 567) if lower else None)):
            if position is not None:
                with Image.open(PROJECT_ROOT / image_path) as image:
                    if image_path == RescueDuelConstants.use_img:
                        # Include the enabled button body; matching Use text
                        # alone also matches a disabled summon item.
                        frame.paste((8, 48, 122), (position[0] - 75, position[1],
                                                 position[0] + image.width, position[1] + image.height))
                    frame.paste(image, position)
        return frame

    def test_upper_high_level_use_alone_missing_header_or_misaligned_close_never_authorize_permit(self):
        for options in ({"lower": False}, {"header": False},
                        {"close": (650, 636)}, {"close": (359, 500)}, {"close": None}):
            with self.subTest(options=options):
                with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
                    observation = entry.detect_entry(self.summon_frame(**options), summoning=True)
                self.assertIsNone(observation.permit_use)

    def test_one_row_duel_disk_overlay_never_exposes_permit_action(self):
        with Image.open(PROJECT_ROOT / "tests/fixtures/rescue_support_items_native.jpg") as frame, \
                mock.patch.object(entry, "_locate", side_effect=self.locate_template):
            observation = entry.detect_entry(frame, summoning=True)
        self.assertTrue(observation.support_items)
        self.assertIsNotNone(observation.close)
        self.assertIsNone(observation.permit_use)

    def test_appeared_is_observed_only_during_summon_and_blocks_background_page(self):
        frame = self.section_frame()
        with Image.open(PROJECT_ROOT / RescueDuelConstants.appeared_img) as appeared:
            frame.paste(appeared, (400, 500))
        with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
            observation = entry.detect_entry(frame, origin=(37, 52), summoning=True)
            ordinary = entry.detect_entry(frame)
        self.assertEqual(observation.appeared, entry.Point(470, 565))
        self.assertIsNone(observation.upper)
        self.assertFalse(observation.progressed)
        self.assertIsNone(ordinary.appeared)
        self.assertIsNotNone(ordinary.upper)

    def test_support_overlay_blocks_section_owned_background(self):
        frame = self.section_frame()
        with Image.open(PROJECT_ROOT / RescueDuelConstants.support_items_header_img) as header, \
                Image.open(PROJECT_ROOT / CommonConstants.close_button_img) as close:
            frame.paste(header, (351, 453))
            frame.paste(close, (359, 682))
        with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
            observation = entry.detect_entry(frame)
        self.assertTrue(observation.owner)
        self.assertTrue(observation.support_items)
        self.assertEqual(observation.close, entry.Point(402, 702))
        self.assertIsNone(observation.upper)
        self.assertFalse(observation.progressed)

    def test_real_templates_ignore_shared_duel_suffix_at_lower_entry_position(self):
        frame = Image.new("RGB", (854, 1081))
        with Image.open(PROJECT_ROOT / RescueDuelConstants.rescue_duel_img) as owner, \
                Image.open(PROJECT_ROOT / RescueDuelConstants.duel_img) as ordinary:
            frame.paste(owner, (394, 974))
            # A variable lower label could contain exactly the ordinary suffix.
            frame.paste(ordinary, (418, 692))
            with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
                no_upper = entry.detect_entry(frame)
                self.assertTrue(no_upper.owner)
                self.assertIsNone(no_upper.upper)
                frame.paste(ordinary, (418, 602))
                actual = entry.detect_entry(frame, origin=(37, 52))
        self.assertEqual(actual.upper, entry.Point(478, 668))

    def test_event_label_and_ordinary_duel_do_not_establish_rescue_ownership(self):
        frame = Image.new("RGB", (854, 1081))
        with Image.open(PROJECT_ROOT / RescueDuelConstants.event_img) as event, \
                Image.open(PROJECT_ROOT / RescueDuelConstants.duel_img) as ordinary:
            frame.paste(event, (400, 300))
            frame.paste(ordinary, (418, 602))
        with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
            observation = entry.detect_entry(frame)
        self.assertFalse(observation.owner)
        self.assertFalse(observation.progressed)

    def test_upper_search_excludes_lower_name_and_uses_same_owner_frame(self):
        frame = Image.new("RGB", (854, 1081))
        owner = SimpleNamespace(left=394, top=974, width=89, height=27)
        upper = SimpleNamespace(left=158, top=47, width=47, height=29)
        def locate_feature(image, crop):
            if image == RescueDuelConstants.rescue_duel_img:
                return owner
            if image == RescueDuelConstants.duel_img:
                self.assertEqual(crop.size, (356, 121))
                return upper
            return None
        with mock.patch.object(entry, "_locate", side_effect=locate_feature) as locate:
            observation = entry.detect_entry(frame, origin=(100, 200))
        self.assertTrue(observation.owner)
        self.assertEqual(observation.upper, entry.Point(541, 816))
        self.assertEqual(locate.call_args_list[1].args, (RescueDuelConstants.rescue_duel_img, frame))
        self.assertEqual(locate.call_args.args[0], RescueDuelConstants.duel_img)
        # Native crop ends at y=677, above the lower entry at y=706.
        self.assertEqual(locate.call_args.args[1].size, (356, 121))

    def test_ready_detection_is_only_in_lower_band_after_owner_disappears(self):
        frame = Image.new("RGB", (854, 1081))
        ready = SimpleNamespace(left=100, top=10, width=60, height=30)
        def locate_feature(image, crop):
            if Path(image).parent.name == "duel logos":
                self.assertEqual(crop.size, (854, 270))
                return ready
            return None
        with mock.patch.object(entry, "_locate", side_effect=locate_feature) as locate:
            observation = entry.detect_entry(frame)
        self.assertTrue(observation.progressed)
        self.assertEqual(observation.ready, entry.Point(130, 836))
        self.assertEqual(locate.call_args.args[1].size, (854, 270))

    def test_native_failure_fixture_prioritizes_popup_over_dimmed_owner(self):
        with Image.open(PROJECT_ROOT / "tests/fixtures/rescue_support_items_native.jpg") as frame:
            self.assertIsNotNone(self.locate_template(RescueDuelConstants.rescue_duel_img, frame))
            with mock.patch.object(entry, "_locate", side_effect=self.locate_template) as locate:
                observation = entry.detect_entry(frame, origin=(0, 8))
        self.assertTrue(observation.support_items)
        self.assertEqual(observation.close, entry.Point(402, 702))
        self.assertTrue(observation.owner)
        self.assertFalse(observation.progressed)
        self.assertIsNone(observation.upper)
        self.assertIsNone(observation.summon)

    def test_support_header_only_and_misaligned_close_block_background(self):
        for close_position in (None, (650, 682), (359, 400)):
            with self.subTest(close_position=close_position):
                frame = Image.new("RGB", (854, 1081))
                with Image.open(PROJECT_ROOT / RescueDuelConstants.support_items_header_img) as title, \
                        Image.open(PROJECT_ROOT / CommonConstants.close_button_img) as close, \
                        Image.open(PROJECT_ROOT / RescueDuelConstants.rescue_duel_img) as owner:
                    frame.paste(title, (351, 453))
                    frame.paste(owner, (394, 974))
                    if close_position:
                        frame.paste(close, close_position)
                with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
                    observation = entry.detect_entry(frame)
                self.assertTrue(observation.support_items)
                self.assertIsNone(observation.close)
                self.assertTrue(observation.owner)

    def test_generic_support_title_without_rescue_owner_is_not_rescue_owned(self):
        frame = Image.new("RGB", (854, 1081))
        with Image.open(PROJECT_ROOT / RescueDuelConstants.support_items_header_img) as title, \
                Image.open(PROJECT_ROOT / CommonConstants.close_button_img) as close:
            frame.paste(title, (351, 453))
            frame.paste(close, (359, 682))
        with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
            observation = entry.detect_entry(frame)
        self.assertTrue(observation.support_items)
        self.assertIsNotNone(observation.close)
        self.assertFalse(observation.owner)
        self.assertFalse(observation.progressed)

    def test_close_only_cannot_authorize_support_item_recovery(self):
        frame = Image.new("RGB", (854, 1081))
        with Image.open(PROJECT_ROOT / CommonConstants.close_button_img) as close:
            frame.paste(close, (359, 682))
        with mock.patch.object(entry, "_locate", side_effect=self.locate_template):
            observation = entry.detect_entry(frame)
        self.assertFalse(observation.support_items)
        self.assertIsNone(observation.close)

    def test_detector_failure_is_not_confirmed_absence(self):
        with mock.patch.object(entry, "_locate", side_effect=OSError("image")):
            with self.assertRaises(OSError):
                entry.detect_entry(Image.new("RGB", (854, 1081)))


class RescueCallSitesTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        self.duel = RescueDuel(None, self.context)

    @mock.patch("duel_module.RescueDuel.select_rescue_entry", return_value=True)
    @mock.patch("duel_module.RescueDuel.ClickUtils.get_img_location", return_value=None)
    def test_work_selects_before_normal_duel_preparation(self, locate, select):
        with mock.patch.object(self.duel, "before_duel") as before, \
                mock.patch.object(self.duel, "in_duel"), \
                mock.patch.object(self.duel, "after_duel"), \
                mock.patch.object(self.duel, "_wait_for_entry_overlay", return_value=False), \
                mock.patch("duel_module.RescueDuel.observe_rescue_activity", return_value=PAGE):
            self.duel.work()
        select.assert_called_once_with(self.duel, required=True, summon_if_absent=False,
                                       use_duel_disk=False)
        before.assert_called_once_with()

    @mock.patch("duel_module.RescueDuel.task_sleep")
    @mock.patch("duel_module.RescueDuel.ClickUtils.click_by_img")
    @mock.patch("duel_module.RescueDuel.ClickUtils.click_by_img_if_exist")
    @mock.patch("duel_module.RescueDuel.select_rescue_entry")
    def test_clear_copy_uses_same_required_selection(self, select, click_if, click, sleep):
        prepare_clear_copy(self.duel)
        select.assert_called_once_with(self.duel, required=True)
        click_if.assert_not_called()
        click.assert_not_called()

    @mock.patch("duel_module.RescueDuel.task_sleep")
    @mock.patch("duel_module.RescueDuel.DuelUtils.get_hao_loc", return_value=None)
    @mock.patch("duel_module.RescueDuel.ClickUtils.get_img_location")
    @mock.patch("duel_module.RescueDuel.select_rescue_entry")
    def test_prepare_uses_same_required_selection(self, select, locate, hao, sleep):
        self.context.special_event_file_name = "go.png"
        locate.side_effect = [entry.Point(100, 100), None, None]
        self.duel.prepare()
        select.assert_called_once_with(self.duel, required=True)
        self.assertIsNone(self.context.special_event_file_name)


if __name__ == "__main__":
    unittest.main()
