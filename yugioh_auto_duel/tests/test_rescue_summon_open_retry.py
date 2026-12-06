"""A submitted summon-entry click is not proof that its popup opened."""

from dataclasses import replace
import unittest
from unittest import mock

from PIL import Image

from tests import test_rescue_duel as fixtures
from util import RescueDuelEntry as entry
from util.TaskControl import TaskCancelled


class SummonOpenRetryTest(unittest.TestCase):
    def setUp(self):
        self.observe = self.enterContext(mock.patch.object(entry, "_observe", return_value=fixtures.NO_BOSS))
        self.click = self.enterContext(mock.patch.object(entry.ClickUtils.pyautogui, "click"))
        self.enterContext(mock.patch.object(entry, "task_sleep"))

    def test_ignored_first_open_retries_fresh_entry_then_spends_once(self):
        scene = "activity"
        opens = 0
        actions = []

        def observe(**kwargs):
            return {"activity": fixtures.NO_BOSS, "permit": fixtures.PERMIT,
                    "appeared": fixtures.APPEARED, "page": fixtures.PAGE}[scene]

        def click(*point, **kwargs):
            nonlocal scene, opens
            if scene == "activity":
                opens += 1
                actions.append("open")
                if opens == 2:
                    scene = "permit"
            elif scene == "permit":
                actions.append("use")
                scene = "appeared"
            elif scene == "appeared":
                actions.append("confirm")
                scene = "page"

        self.observe.side_effect = observe
        self.click.side_effect = click
        self.assertEqual(entry._summon_own_boss(allow_high_level=True), fixtures.PAGE)
        self.assertEqual(actions, ["open", "open", "use", "confirm"])

    def test_native_still_on_clean_activity_with_no_popup(self):
        with Image.open(fixtures.PROJECT_ROOT / "tests/fixtures/rescue_summon_open_no_progress_native.png").convert("RGB") as frame, \
                mock.patch.object(entry, "_locate", side_effect=fixtures.RescuePageDetectionTest.locate_template):
            observation = entry.detect_entry(frame, summoning=True, origin=(37, 52))
        self.assertEqual(frame.size, (1385, 1176))
        self.assertTrue(observation.owner)
        self.assertTrue(observation.activity_clear)
        self.assertEqual(observation.summon, entry.Point(663, 699))
        self.assertFalse(observation.support_items)
        self.assertFalse(observation.summon_unavailable)
        self.assertIsNone(observation.upper)

    def test_persistent_entry_is_bounded_and_reports_no_open(self):
        for high_level in (False, True):
            with self.subTest(high_level=high_level):
                self.click.reset_mock()
                with self.assertRaisesRegex(entry.RescueEntryError, "入口点击3次后仍未打开"):
                    entry._summon_own_boss(allow_high_level=high_level)
                self.assertEqual(self.click.call_count, 3)
                self.assertEqual([call.args for call in self.click.call_args_list], [fixtures.NO_BOSS.summon] * 3)

    def test_popup_or_appeared_before_clean_streak_does_not_reopen(self):
        for forward, expected in ((fixtures.PERMIT, [fixtures.PERMIT.permit_use, fixtures.APPEARED.appeared]),
                                  (fixtures.APPEARED, [fixtures.APPEARED.appeared])):
            with self.subTest(forward=forward):
                self.click.reset_mock()
                tail = [fixtures.APPEARED, fixtures.PAGE] if forward.support_items else [fixtures.PAGE]
                self.observe.side_effect = [fixtures.NO_BOSS] * 3 + [forward] + tail
                self.assertEqual(entry._summon_own_boss(), fixtures.PAGE)
                self.assertEqual([call.args for call in self.click.call_args_list], [fixtures.NO_BOSS.summon] + expected)

    def test_delayed_popup_after_last_open_is_still_observed(self):
        self.observe.side_effect = ([fixtures.NO_BOSS] * 9
                                    + [fixtures.PERMIT, fixtures.APPEARED, fixtures.PAGE])
        self.assertEqual(entry._summon_own_boss(), fixtures.PAGE)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon] * 3 + [fixtures.PERMIT.permit_use, fixtures.APPEARED.appeared])

    def test_retries_fresh_moved_entry_coordinates(self):
        moved = replace(fixtures.NO_BOSS, summon=entry.Point(620, 700))
        self.observe.side_effect = [fixtures.NO_BOSS] + [moved] * 3 + [fixtures.PERMIT, fixtures.APPEARED, fixtures.PAGE]
        self.assertEqual(entry._summon_own_boss(), fixtures.PAGE)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon, moved.summon, fixtures.PERMIT.permit_use, fixtures.APPEARED.appeared])

    def test_unknown_dim_dialogue_and_matching_reset_clean_streak(self):
        for blocked in (entry.Observation(), replace(fixtures.NO_BOSS, activity_clear=False),
                        replace(fixtures.NO_BOSS, dialogue=True),
                        replace(fixtures.NO_BOSS, matching=True)):
            with self.subTest(blocked=blocked):
                self.click.reset_mock()
                self.observe.side_effect = [fixtures.NO_BOSS] * 3 + [blocked] + [fixtures.NO_BOSS] * 2 + [fixtures.PERMIT, fixtures.APPEARED, fixtures.PAGE]
                self.assertEqual(entry._summon_own_boss(), fixtures.PAGE)
                self.assertEqual([call.args for call in self.click.call_args_list],
                                 [fixtures.NO_BOSS.summon, fixtures.PERMIT.permit_use, fixtures.APPEARED.appeared])

    def test_results_and_ignored_click_share_three_open_budget(self):
        result = entry.Observation(results=True, result_action=entry.Point(440, 980), result_kind="next")
        scene = "activity"
        opens = 0

        def observe(**kwargs):
            return result if scene == "result" else fixtures.NO_BOSS

        def click(*point, **kwargs):
            nonlocal scene, opens
            if scene == "result":
                scene = "activity"
            else:
                opens += 1
                if opens == 2:
                    scene = "result"

        self.observe.side_effect = observe
        self.click.side_effect = click
        with self.assertRaisesRegex(entry.RescueEntryError, "入口点击3次"):
            entry._summon_own_boss()
        self.assertEqual(opens, 3)
        self.assertEqual(self.click.call_count, 4)

    def test_unrecognized_popup_never_reopens_and_keeps_item_status_error(self):
        self.observe.side_effect = [fixtures.NO_BOSS] + [fixtures.SUPPORT] * 20
        with self.assertRaisesRegex(entry.RescueEntryError, "召唤物品的可用状态"):
            entry._summon_own_boss()
        self.click.assert_called_once()

    def test_observed_popup_then_activity_does_not_claim_popup_never_opened(self):
        self.observe.side_effect = [fixtures.NO_BOSS, fixtures.SUPPORT] + [fixtures.NO_BOSS] * 20
        with self.assertRaisesRegex(entry.RescueEntryError, "召唤物品的可用状态"):
            entry._summon_own_boss()
        self.assertEqual(self.click.call_count, entry.SUMMON_MAX_OPEN_INPUTS)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon] * entry.SUMMON_MAX_OPEN_INPUTS)

    def test_post_use_or_confirmation_activity_never_reopens_or_reuses(self):
        for prefix in ([fixtures.NO_BOSS, fixtures.PERMIT],
                       [fixtures.NO_BOSS, fixtures.PERMIT, fixtures.APPEARED]):
            with self.subTest(prefix=prefix):
                self.click.reset_mock()
                self.observe.side_effect = prefix + [fixtures.NO_BOSS] * 20
                with self.assertRaises(entry.RescueEntryError):
                    entry._summon_own_boss()
                self.assertEqual(self.click.call_count, len(prefix))
                self.assertEqual(self.click.call_args_list[0].args, fixtures.NO_BOSS.summon)

    def test_pause_generation_resets_retry_streak(self):
        # The generation changes after two clean frames. Two more frames in
        # the new generation are insufficient before the popup arrives.
        observations = [(0, fixtures.NO_BOSS)] * 3 + [(1, fixtures.NO_BOSS)] * 2 + [
            (1, fixtures.PERMIT), (1, fixtures.APPEARED), (1, fixtures.PAGE)]
        with mock.patch.object(entry, "_owned_observation", return_value=(0, fixtures.NO_BOSS)), \
                mock.patch.object(entry, "_stable_observation", side_effect=observations[1:]), \
                mock.patch.object(entry, "checkpoint", side_effect=[0, 1, 1]):
            self.assertEqual(entry._summon_own_boss(), fixtures.PAGE)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon, fixtures.PERMIT.permit_use, fixtures.APPEARED.appeared])

    def test_pause_before_retry_input_discards_streak_and_target(self):
        moved = replace(fixtures.NO_BOSS, summon=entry.Point(620, 700))
        observations = [(0, fixtures.NO_BOSS)] * 3 + [(1, moved)] * 3 + [
            (1, fixtures.PERMIT), (1, fixtures.APPEARED), (1, fixtures.PAGE)]
        with mock.patch.object(entry, "_owned_observation", return_value=(0, fixtures.NO_BOSS)), \
                mock.patch.object(entry, "_stable_observation", side_effect=observations), \
                mock.patch.object(entry, "checkpoint", side_effect=[0, 1, 1, 1, 1]):
            self.assertEqual(entry._summon_own_boss(), fixtures.PAGE)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon, moved.summon, fixtures.PERMIT.permit_use, fixtures.APPEARED.appeared])

    def test_stop_or_input_failure_during_retry_does_not_continue(self):
        self.observe.return_value = fixtures.NO_BOSS
        self.click.side_effect = [None, OSError("input failed")]
        with self.assertRaises(OSError):
            entry._summon_own_boss()
        self.assertEqual(self.click.call_count, 2)
        self.click.reset_mock(side_effect=True)
        with mock.patch.object(entry, "task_sleep", side_effect=[None, None, TaskCancelled]):
            with self.assertRaises(TaskCancelled):
                entry._summon_own_boss()
        self.click.assert_called_once()

    def test_capture_failure_during_retry_confirmation_stops_without_retry(self):
        self.observe.side_effect = [fixtures.NO_BOSS] * 3 + [OSError("capture failed")]
        with self.assertRaises(OSError):
            entry._summon_own_boss()
        self.click.assert_called_once()

    def test_initial_dialogue_with_background_entry_never_clicks(self):
        self.observe.return_value = replace(fixtures.NO_BOSS, dialogue=True)
        with self.assertRaises(entry.RescueEntryError):
            entry._summon_own_boss()
        self.click.assert_not_called()


if __name__ == "__main__":
    unittest.main()
