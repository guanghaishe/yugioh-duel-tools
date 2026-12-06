"""Confirmed rescue requests survive helper handoffs and late completion."""

from dataclasses import replace
from types import SimpleNamespace
import threading
import unittest
from unittest import mock

from PIL import Image, ImageEnhance

from tests import test_rescue_duel as fixtures
from constant import CommonConstants, RescueDuelConstants
from duel_module.BaseDuel import BaseDuel
from duel_module.RescueDuel import RescueDuel
from util import RescueDuelEntry as entry
from util.TaskControl import TaskCancelled, TaskControl, task_scope


MATCHING = entry.Observation(matching=True)
ENDED = entry.Observation(battle_end=entry.Point(424, 1066))
RESCUE = replace(fixtures.NO_BOSS, rescue=entry.Point(440, 980), scroll_anchor=entry.Point(440, 950))


class NativeBattleHandoffTest(unittest.TestCase):
    def setUp(self):
        self.frame = Image.open(fixtures.PROJECT_ROOT / "tests/fixtures/rescue_matching_finished_native.png").convert("RGB")
        self.addCleanup(self.frame.close)
        self.enterContext(mock.patch.object(entry, "_locate", side_effect=fixtures.RescuePageDetectionTest.locate_template))

    def test_native_replay_and_end_are_a_battle_not_an_old_confirmation(self):
        observation = entry.detect_entry(self.frame, rescuing=True, origin=(37, 52))
        self.assertEqual(self.frame.size, (1394, 1121))
        self.assertIsNotNone(observation.battle_end)
        self.assertTrue(451 <= observation.battle_end.x <= 473)
        self.assertTrue(1107 <= observation.battle_end.y <= 1129)
        self.assertFalse(observation.results)
        self.assertFalse(observation.owner)

    def test_generic_good_without_replay_cannot_establish_completed_battle(self):
        self.frame.paste((0, 0, 0), (41, 915, 219, 955))
        observation = entry.detect_entry(self.frame, rescuing=True)
        self.assertIsNone(observation.battle_end)
        self.assertTrue(observation.results)
        self.assertEqual(observation.result_kind, "confirm")

    def test_replay_without_aligned_good_and_misaligned_pair_cannot_establish_end(self):
        end = self.frame.crop((380, 1051, 469, 1082))
        self.frame.paste((0, 0, 0), (315, 1020, 550, 1110))
        self.assertIsNone(entry.detect_entry(self.frame, rescuing=True).battle_end)
        self.frame.paste(end, (650, 1051))
        self.assertIsNone(entry.detect_entry(self.frame, rescuing=True).battle_end)

    def test_dimmed_replay_and_foreground_results_keep_priority(self):
        replay = self.frame.crop((41, 915, 219, 955))
        self.frame.paste(ImageEnhance.Brightness(replay).enhance(0.2), (41, 915))
        self.assertIsNone(entry.detect_entry(self.frame, rescuing=True).battle_end)
        original = fixtures.RescuePageDetectionTest.locate_template
        for path in (CommonConstants.next_step_img, RescueDuelConstants.completed_rescue_banner_img,
                     RescueDuelConstants.completed_raid_banner_img):
            def locate(image_path, frame):
                if image_path == path:
                    return SimpleNamespace(left=100, top=100, width=100, height=40)
                return original(image_path, frame)
            with self.subTest(path=path), mock.patch.object(entry, "_locate", side_effect=locate):
                self.assertTrue(entry.detect_entry(self.frame, rescuing=True).results)
        with mock.patch.object(entry, "_matching_overlay", return_value=True):
            observation = entry.detect_entry(self.frame, rescuing=True)
            self.assertTrue(observation.matching)
            self.assertIsNone(observation.battle_end)

    def test_old_participants_and_completed_rescue_are_not_completed_battle(self):
        for filename in ("rescue_participants_late_native.png", "rescue_completed_banner_native.png",
                         "rescue_completed_raid_native.png"):
            path = fixtures.PROJECT_ROOT / "tests/fixtures" / filename
            with self.subTest(filename=filename), Image.open(path).convert("RGB") as frame:
                observation = entry.detect_entry(frame, rescuing=True)
                self.assertIsNone(observation.battle_end)
                self.assertTrue(observation.results)

    def test_bright_replay_with_dimmed_end_cannot_establish_completed_battle(self):
        end = self.frame.crop((380, 1051, 469, 1082))
        self.frame.paste(ImageEnhance.Brightness(end).enhance(0.2), (380, 1051))
        self.assertIsNone(entry._completed_battle(self.frame, (37, 52)))
        self.assertIsNone(entry.detect_entry(self.frame, rescuing=True).battle_end)

    def test_clipped_end_pairing_band_is_unknown_without_an_oversized_match(self):
        # Replay remains complete, but the expected end-button band is narrower
        # than its template or entirely below the captured frame.
        for bounds in ((0, 0, 390, self.frame.height), (0, 0, self.frame.width, 960)):
            with self.subTest(bounds=bounds), self.frame.crop(bounds) as clipped:
                self.assertIsNotNone(entry._locate(RescueDuelConstants.completed_battle_replay_img, clipped))
                self.assertIsNone(entry._completed_battle(clipped, (37, 52)))


class MatchingHandoffTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        self.bot = BaseDuel(SimpleNamespace(duel_type="rescue_duel"), self.context)
        self.observe = self.enterContext(mock.patch.object(entry, "_observe"))
        self.click = self.enterContext(mock.patch.object(entry.ClickUtils.pyautogui, "click"))
        self.enterContext(mock.patch.object(entry, "task_sleep"))

    def test_activity_handoff_retains_confirmed_request_across_long_loading(self):
        self.observe.side_effect = [fixtures.NO_BOSS] + [entry.Observation()] * 100 + [fixtures.READY]
        self.assertFalse(self.bot._refresh_after_matching())
        self.assertEqual(self.context.duel_loc, fixtures.READY.ready)
        self.assertTrue(self.context.duel_success_flag)
        self.click.assert_not_called()

    def test_activity_handoff_to_finished_battle_propagates_true_without_click_or_count(self):
        self.observe.side_effect = [fixtures.NO_BOSS] + [entry.Observation()] * 100 + [ENDED]
        self.assertTrue(self.bot._refresh_after_matching())
        self.assertIsNone(self.context.duel_loc)
        self.click.assert_not_called()

    def test_request_input_or_matching_then_long_loading_reaches_battle_end(self):
        for start in (RESCUE, MATCHING):
            with self.subTest(start=start):
                self.click.reset_mock()
                self.observe.side_effect = [start] + [entry.Observation()] * 100 + [ENDED]
                self.assertTrue(entry.wait_for_rescue_entry(self.bot))
                self.assertEqual(self.click.call_count, int(start == RESCUE))

    def test_unconfirmed_unknown_or_stale_completed_battle_still_fails_bounded(self):
        for unknown in (entry.Observation(), ENDED):
            with self.subTest(unknown=unknown):
                self.context.duel_success_flag = True
                self.observe.side_effect = None
                self.observe.return_value = unknown
                with self.assertRaises(entry.RescueEntryError):
                    entry.wait_for_rescue_entry(self.bot)
                self.assertFalse(self.context.duel_success_flag)
        self.click.assert_not_called()

    def test_confirmed_request_does_not_turn_old_results_into_new_battle(self):
        for kind in ("participants", "next", "completed_rescue", "completed_raid", "confirm"):
            with self.subTest(kind=kind):
                self.observe.side_effect = [entry.Observation(results=True, result_kind=kind)]
                with self.assertRaises(entry.RescueEntryError):
                    entry.wait_for_rescue_entry(self.bot, confirmed_request=True)
        self.click.assert_not_called()

    def test_handoff_can_reenter_fresh_activity_control_then_resume_ready(self):
        moved = replace(RESCUE, rescue=entry.Point(520, 1000))
        self.observe.side_effect = [fixtures.NO_BOSS] + [entry.Observation()] * 100 + [moved, fixtures.READY]
        self.assertFalse(self.bot._refresh_after_matching())
        self.click.assert_called_once()
        self.assertEqual(self.click.call_args.args, moved.rescue)

    def test_pause_generation_reobserves_handoff_target(self):
        moved = replace(RESCUE, rescue=entry.Point(520, 1000))
        with mock.patch.object(entry, "_stable_observation", side_effect=[(0, RESCUE), (1, moved), (1, ENDED)]), \
                mock.patch.object(entry, "checkpoint", side_effect=[1, 1]):
            self.assertTrue(entry.wait_for_rescue_entry(self.bot, confirmed_request=True))
        self.click.assert_called_once()
        self.assertEqual(self.click.call_args.args, moved.rescue)

    def test_capture_or_input_failure_stops_confirmed_wait(self):
        for observations in ([OSError("capture failed")], [RESCUE]):
            with self.subTest(observations=observations):
                self.click.reset_mock()
                self.observe.side_effect = observations
                self.click.side_effect = OSError("input failed")
                with self.assertRaises(entry.RescueEntryError):
                    entry.wait_for_rescue_entry(self.bot, confirmed_request=True)
                self.assertFalse(self.context.duel_success_flag)

    def test_stop_while_paused_interrupts_inherited_wait_without_inputs(self):
        control = TaskControl()
        observed = threading.Event()
        errors = []

        def observe(**kwargs):
            control.pause()
            observed.set()
            return entry.Observation()

        def run():
            try:
                with task_scope(control):
                    entry.wait_for_rescue_entry(self.bot, confirmed_request=True)
            except BaseException as exc:
                errors.append(exc)

        self.observe.side_effect = observe
        # setUp mocks the wait; restore the cooperative wait for this test.
        with mock.patch.object(entry, "task_sleep", side_effect=lambda seconds: control.wait(seconds)):
            worker = threading.Thread(target=run)
            worker.start()
            self.assertTrue(observed.wait(2))
            control.stop()
            worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], TaskCancelled)
        self.click.assert_not_called()

    def test_inherited_wait_resumes_after_pause_without_losing_request(self):
        control = TaskControl()
        paused = threading.Event()
        outcomes = []
        first = True

        def observe(**kwargs):
            nonlocal first
            if first:
                first = False
                control.pause()
                paused.set()
                return entry.Observation()
            return fixtures.READY

        def run():
            with task_scope(control):
                outcomes.append(entry.wait_for_rescue_entry(self.bot, confirmed_request=True))

        self.observe.side_effect = observe
        worker = threading.Thread(target=run)
        worker.start()
        self.assertTrue(paused.wait(2))
        self.assertEqual(outcomes, [])
        self.click.assert_not_called()
        control.resume()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(outcomes, [False])
        self.assertEqual(self.context.duel_loc, fixtures.READY.ready)

    def test_worker_hands_completed_battle_through_before_in_after_once(self):
        bot = RescueDuel(SimpleNamespace(rescue_duel_summons_per_rescue=7), self.context)
        observations = iter([RESCUE, MATCHING] + [entry.Observation()] * 100 + [ENDED])
        self.observe.side_effect = lambda **kwargs: next(observations, ENDED)
        end_clicks = []

        def end_click(point):
            self.assertEqual(bot.completed_duels, 0)
            end_clicks.append(point)
            return True

        def settled():
            self.assertEqual(bot.completed_duels, 0)
            self.assertEqual(end_clicks, [ENDED.battle_end])

        with mock.patch.object(bot, "_wait_for_entry_overlay", return_value=False), \
                mock.patch("duel_module.RescueDuel.observe_rescue_activity", return_value=fixtures.NO_BOSS), \
                mock.patch("duel_module.BaseDuel.ClickUtils.get_img_location",
                           side_effect=lambda path, **kwargs: ENDED.battle_end if path == CommonConstants.end_duel_img else None), \
                mock.patch("duel_module.BaseDuel.ClickUtils.click_by_location", side_effect=end_click), \
                mock.patch("duel_module.BaseDuel.CommonUtils.click_retry"), \
                mock.patch("duel_module.BaseDuel.task_sleep"), \
                mock.patch.object(bot, "before_duel", wraps=bot.before_duel) as before, \
                mock.patch.object(bot, "in_duel", wraps=bot.in_duel) as battle, \
                mock.patch.object(bot, "after_duel", side_effect=settled) as after:
            bot.work()
        before.assert_called_once()
        battle.assert_called_once()
        after.assert_called_once()
        self.assertEqual(bot.completed_duels, 1)
        self.assertEqual(self.click.call_count, 1)


if __name__ == "__main__":
    unittest.main()
