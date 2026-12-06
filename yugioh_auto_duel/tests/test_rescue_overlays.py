import unittest
import threading
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from tests import test_rescue_duel as rescue_tests
from constant import CommonConstants, RescueDuelConstants
from duel_module.BaseDuel import BaseDuel
from duel_module.RescueDuel import RescueDuel
from util import RescueDuelEntry as entry
from util.TaskControl import TaskCancelled, TaskControl, task_scope


MATCHING = entry.Observation(matching=True)
RESULT = entry.Observation(results=True, result_action=entry.Point(460, 980))
PAGE, NO_BOSS, READY = rescue_tests.PAGE, rescue_tests.NO_BOSS, rescue_tests.READY


class NativeOverlayTest(unittest.TestCase):
    def detect(self, filename, **kwargs):
        with Image.open(rescue_tests.PROJECT_ROOT / "tests/fixtures" / filename).convert("RGB") as frame, \
                mock.patch.object(entry, "_locate", side_effect=rescue_tests.RescuePageDetectionTest.locate_template):
            return entry.detect_entry(frame, origin=(37, 52), **kwargs)

    def test_participant_result_blocks_background_summon_in_same_frame(self):
        for flags in ({}, {"rescuing": True}, {"summoning": True}):
            with self.subTest(flags=flags):
                observation = self.detect("rescue_participants_late_native.png", **flags)
                self.assertIsNone(observation.summon)
                self.assertIsNone(observation.rescue)
                self.assertTrue(observation.results)
                self.assertEqual(observation.result_action, entry.Point(531, 1088))
                self.assertFalse(observation.rescue_progressed)

    def test_matching_blocks_visible_final_options_in_same_frame(self):
        observation = self.detect("rescue_matching_overlay_native.png", rescuing=True)
        self.assertTrue(getattr(observation, "matching", False))
        self.assertIsNone(observation.ready)
        self.assertFalse(observation.rescue_progressed)

    def test_matching_text_requires_its_aligned_panel(self):
        with Image.open(rescue_tests.PROJECT_ROOT / RescueDuelConstants.matching_text_img) as text, \
                Image.open(rescue_tests.PROJECT_ROOT / RescueDuelConstants.matching_panel_corner_img) as corner:
            for positions in ((None, (128, 384)), ((287, 498), None),
                              ((287, 498), (800, 384)), ((287, 498), (128, 384))):
                with self.subTest(positions=positions):
                    frame = Image.new("RGB", (1400, 1100))
                    if positions[0]:
                        frame.paste(text, positions[0])
                    if positions[1]:
                        frame.paste(corner, positions[1])
                    with mock.patch.object(entry, "_locate", side_effect=rescue_tests.RescuePageDetectionTest.locate_template):
                        observation = entry.detect_entry(frame, rescuing=True)
                    self.assertEqual(observation.matching, positions == ((287, 498), (128, 384)))

    def test_participants_header_without_button_still_blocks_background(self):
        fixture = rescue_tests.PROJECT_ROOT / "tests/fixtures/rescue_participants_late_native.png"
        with Image.open(fixture).convert("RGB") as frame:
            # Hide the Next animation only; the panel and its background remain.
            frame.paste((0, 0, 0), (340, 1000, 720, 1085))
            with mock.patch.object(entry, "_locate", side_effect=rescue_tests.RescuePageDetectionTest.locate_template):
                observation = entry.detect_entry(frame, rescuing=True)
        self.assertTrue(observation.results)
        self.assertIsNone(observation.result_action)
        self.assertIsNone(observation.summon)


class SettlementOverlayTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        self.bot = RescueDuel(None, self.context)
        self.observe = self.enterContext(mock.patch.object(entry, "_observe"))
        self.click = self.enterContext(mock.patch.object(entry.ClickUtils.pyautogui, "click"))
        self.scroll = self.enterContext(mock.patch.object(entry.ClickUtils.pyautogui, "scroll"))
        self.enterContext(mock.patch.object(entry, "task_sleep"))

    def test_delayed_results_reset_clean_confirmation_until_all_overlays_clear(self):
        self.observe.side_effect = [NO_BOSS, RESULT, NO_BOSS, RESULT,
                                    NO_BOSS, entry.Observation(results=True), RESULT,
                                    NO_BOSS, NO_BOSS, NO_BOSS]
        observation = entry.observe_rescue_activity(self.bot, stable_polls=3)
        self.assertEqual(observation, NO_BOSS)
        self.assertEqual(self.observe.call_count, 10)
        self.assertEqual([call.args for call in self.click.call_args_list], [RESULT.result_action] * 3)
        self.scroll.assert_not_called()

    def test_summon_preflight_drains_results_and_observes_clean_page_before_spending(self):
        self.observe.side_effect = ([NO_BOSS] * 3 + [RESULT] + [NO_BOSS] * 3
                                    + [rescue_tests.PERMIT, rescue_tests.APPEARED, PAGE])
        self.assertEqual(entry.summon_own_boss(self.bot), PAGE)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [RESULT.result_action, NO_BOSS.summon, rescue_tests.PERMIT.permit_use,
                          rescue_tests.APPEARED.appeared])

    def test_late_result_at_own_entry_click_boundary_only_advances_result(self):
        self.observe.side_effect = [PAGE, RESULT] + [PAGE] * 3 + [rescue_tests.DIALOGUE]
        self.assertTrue(entry.select_rescue_entry(self.bot, required=True, summon_if_absent=False))
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [RESULT.result_action, (441, 706)])

    def test_persistent_results_or_header_stops_without_background_input(self):
        for observation in (RESULT, entry.Observation(results=True)):
            with self.subTest(observation=observation):
                self.context.duel_success_flag = True
                self.click.reset_mock()
                self.observe.side_effect = None
                self.observe.return_value = observation
                with self.assertRaises(entry.RescueEntryError):
                    entry.observe_rescue_activity(self.bot, stable_polls=3)
                self.assertFalse(self.context.duel_success_flag)
                self.assertLessEqual(self.click.call_count, 10)
                for call in self.click.call_args_list:
                    self.assertEqual(call.args, RESULT.result_action)
                self.scroll.assert_not_called()

    def test_result_capture_and_click_failure_are_errors(self):
        for failure in ("capture", "click"):
            with self.subTest(failure=failure):
                self.context.duel_success_flag = True
                self.observe.side_effect = OSError("capture") if failure == "capture" else None
                self.observe.return_value = RESULT
                self.click.side_effect = OSError("input") if failure == "click" else None
                with self.assertRaises(entry.RescueEntryError):
                    entry.observe_rescue_activity(self.bot, stable_polls=3)
                self.assertFalse(self.context.duel_success_flag)

    def test_result_failure_prevents_rotation_and_completed_battle_commit(self):
        self.bot.rotation_phase = "owned_batch"
        self.bot._batch_boss_active = True
        self.observe.side_effect = [PAGE, RESULT] + [RESULT] * 30
        with mock.patch.object(self.bot, "_wait_for_entry_overlay", return_value=False), \
                mock.patch("duel_module.RescueDuel.ClickUtils.get_img_location", return_value=None), \
                mock.patch("duel_module.RescueDuel.select_rescue_entry", return_value=True), \
                mock.patch.object(self.bot, "before_duel"), \
                mock.patch.object(self.bot, "in_duel"), \
                mock.patch.object(self.bot, "after_duel"):
            with self.assertRaises(entry.RescueEntryError):
                self.bot.work()
        self.assertEqual((self.bot.completed_summons, self.bot.completed_duels), (0, 0))
        self.assertEqual(self.bot.rotation_phase, "owned_batch")


class MatchingLifecycleTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=READY.ready)
        self.bot = BaseDuel(SimpleNamespace(duel_type="rescue_duel"), self.context)
        self.state = "options"
        self.match_polls = 0
        self.observe = self.enterContext(mock.patch.object(entry, "_observe", side_effect=self.observe_scene))
        self.click = self.enterContext(mock.patch("duel_module.BaseDuel.ClickUtils.click_by_location", side_effect=self.click_option))
        self.raw_click = self.enterContext(mock.patch.object(entry.ClickUtils.pyautogui, "click"))
        self.image_click = self.enterContext(mock.patch("duel_module.BaseDuel.ClickUtils.click_by_img", return_value=True))
        self.enterContext(mock.patch("duel_module.BaseDuel.task_sleep"))
        self.enterContext(mock.patch.object(entry, "task_sleep"))
        self.enterContext(mock.patch.object(self.bot, "_dismiss_appearance_popup"))
        self.enterContext(mock.patch("duel_module.BaseDuel.CommonUtils.click_retry"))
        self.logos = self.enterContext(mock.patch("duel_module.BaseDuel.DuelUtils.get_all_duel_logo_locs", return_value=[READY.ready, entry.Point(800, 900)]))
        self.logo = self.enterContext(mock.patch("duel_module.BaseDuel.DuelUtils.get_duel_logo_loc", side_effect=lambda: READY.ready if self.state == "options" else None))
        self.locate = self.enterContext(mock.patch("duel_module.BaseDuel.ClickUtils.get_img_location", return_value=None))

    def observe_scene(self, **kwargs):
        if self.state == "matching":
            self.match_polls += 1
            if self.match_polls > 100:
                self.state = "battle"
            else:
                return MATCHING
        return READY if self.state == "options" else entry.Observation()

    def click_option(self, point):
        self.assertEqual(self.state, "options", "must never click beneath matching")
        self.state = "matching"
        return True

    def test_matching_after_final_click_waits_past_limits_without_second_option_click(self):
        self.bot.before_duel()
        self.assertEqual(self.state, "battle")
        self.assertEqual(self.match_polls, 101)
        self.click.assert_called_once_with(READY.ready)
        self.image_click.assert_not_called()
        self.raw_click.assert_not_called()
        self.assertTrue(self.context.duel_success_flag)

    def test_options_returned_after_many_matches_are_relocated_without_retry_consumption(self):
        requests = 0
        current = READY.ready

        def click(point):
            nonlocal requests
            self.assertEqual(point, current)
            requests += 1
            self.state = "matching"
            self.match_polls = 0
            return True

        def observe(**kwargs):
            nonlocal current
            if self.state == "matching":
                self.match_polls += 1
                if self.match_polls < 8:
                    return MATCHING
                self.state = "battle" if requests == 5 else "options"
                current = entry.Point(450 + requests * 10, 900)
            return entry.Observation(ready=current) if self.state == "options" else entry.Observation()

        self.observe.side_effect = observe
        self.click.side_effect = click
        self.logos.side_effect = lambda: [current]
        self.bot.before_duel()
        self.assertEqual(requests, 5)
        self.assertEqual(self.click.call_count, 5)
        self.assertEqual(self.state, "battle")
        self.assertTrue(self.context.duel_success_flag)
        self.image_click.assert_not_called()

    def test_matching_before_final_click_waits_and_uses_only_fresh_target(self):
        self.state = "matching"
        moved = entry.Point(530, 940)
        self.observe.side_effect = [MATCHING] * 30 + [entry.Observation(ready=moved)] * 20
        self.context.duel_loc = READY.ready
        self.logos.return_value = [moved]
        self.logo.return_value = None
        self.logo.side_effect = None
        self.click.side_effect = lambda point: self.assertEqual(point, moved) or True
        self.bot.before_duel()
        self.click.assert_called_once_with(moved)
        self.assertTrue(self.context.duel_success_flag)

    def test_pause_during_overlay_check_discards_pre_pause_option_locations(self):
        control = TaskControl()
        moved = entry.Point(530, 940)
        current = READY.ready
        paused_once = False

        def observe(**kwargs):
            nonlocal current, paused_once
            if self.logos.called and not paused_once:
                # The game keeps moving while the task is paused. The overlay
                # check must not make its earlier option coordinates current.
                control.pause()
                current = moved
                control.resume()
                paused_once = True
            return entry.Observation(ready=current)

        self.observe.side_effect = observe
        self.logos.side_effect = lambda: [current]
        self.click.side_effect = lambda point: self.assertEqual(point, moved) or True
        self.logo.side_effect = None
        self.logo.return_value = None
        with task_scope(control):
            self.bot.before_duel()
        self.assertTrue(paused_once)
        self.assertEqual(self.logos.call_count, 2)
        self.click.assert_called_once_with(moved)
        self.assertTrue(self.context.duel_success_flag)

    def test_match_appears_during_dialogue_delay_blocks_background_dialogue_and_cancel(self):
        self.context.duel_loc = None
        self.state = "dialogue"
        self.locate.return_value = READY.ready
        sleep_calls = 0

        def delay(seconds):
            nonlocal sleep_calls
            if seconds == 2:
                sleep_calls += 1
                self.state = "matching"

        with mock.patch("duel_module.BaseDuel.task_sleep", side_effect=delay):
            self.bot.before_duel()
        self.assertEqual(self.state, "battle")
        self.assertGreater(sleep_calls, 0)
        self.image_click.assert_not_called()
        self.click.assert_not_called()

    def test_startup_pending_match_bypasses_map_recovery_and_is_reset_by_new_start(self):
        self.state = "matching"
        self.context.duel_success_flag = False
        with mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page") as map_read:
            self.bot.prepare_task()
            map_read.assert_not_called()
        self.assertTrue(self.context.rescue_matching_pending)
        self.assertTrue(self.context.duel_success_flag)
        self.image_click.assert_not_called()
        self.click.assert_not_called()
        with mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page", return_value=SimpleNamespace(mode=None, overlay=None)):
            self.bot.prepare_task()
        self.assertFalse(self.context.rescue_matching_pending)

    def test_pending_match_is_consumed_by_rescue_worker_without_activity_entry_or_summon(self):
        self.context.rescue_matching_pending = True
        bot = RescueDuel(SimpleNamespace(rescue_duel_summons_per_rescue=1), self.context)
        with mock.patch.object(bot, "_wait_for_entry_overlay", return_value=False), \
                mock.patch("duel_module.RescueDuel.observe_rescue_activity", return_value=NO_BOSS) as observe, \
                mock.patch("duel_module.RescueDuel.summon_own_boss") as summon, \
                mock.patch("duel_module.RescueDuel.wait_for_rescue_entry") as rescue, \
                mock.patch.object(bot, "before_duel") as before, \
                mock.patch.object(bot, "in_duel"), mock.patch.object(bot, "after_duel"):
            bot.work()
        summon.assert_not_called()
        rescue.assert_not_called()
        observe.assert_called_once_with(bot, stable_polls=3)
        before.assert_called_once()
        self.assertTrue(bot._resume_matching_request)
        self.assertFalse(self.context.rescue_matching_pending)
        self.assertEqual(bot.completed_duels, 1)
        self.assertEqual(bot.rotation_phase, "owned_batch")

    def test_in_battle_wait_recovers_options_when_matching_returns_to_preparation(self):
        self.state = "matching"
        self.context.duel_loc = None
        with mock.patch.object(self.bot, "_refresh_after_matching", return_value=False), \
                mock.patch.object(self.bot, "before_duel") as prepare:
            self.locate.return_value = entry.Point(500, 500)
            self.click.side_effect = None
            self.click.return_value = True
            self.bot.in_duel()
        prepare.assert_called_once()

    def test_known_activity_after_matching_retries_fresh_rescue_instead_of_battle_loading(self):
        rescue = entry.Observation(owner=True, activity_clear=True, summon=NO_BOSS.summon, rescue=entry.Point(500, 980))
        self.observe.side_effect = [NO_BOSS, rescue, READY]
        self.assertFalse(self.bot._refresh_after_matching())
        self.raw_click.assert_called_once()
        self.assertEqual(self.raw_click.call_args.args, rescue.rescue)
        self.assertEqual(self.context.duel_loc, READY.ready)
        self.assertTrue(self.context.duel_success_flag)

    def test_arbitrary_unknown_is_not_positive_matching(self):
        self.state = "battle"
        self.context.duel_loc = None
        self.bot.before_duel()
        self.assertFalse(self.context.duel_success_flag)
        self.click.assert_not_called()
        self.image_click.assert_not_called()

    def test_capture_error_while_matching_stops_without_click(self):
        self.observe.side_effect = [MATCHING, OSError("capture")]
        with self.assertRaises(entry.RescueEntryError):
            self.bot.before_duel()
        self.assertFalse(self.context.duel_success_flag)
        self.click.assert_not_called()


class MatchingControlTest(unittest.TestCase):
    def test_positive_matching_pause_resume_or_paused_stop_never_clicks_background(self):
        for stop in (False, True):
            with self.subTest(stop=stop):
                control = TaskControl()
                paused = threading.Event()
                errors = []
                observations = 0
                bot = RescueDuel(None, SimpleNamespace(duel_success_flag=True, duel_loc=None))

                def observe(**kwargs):
                    nonlocal observations
                    observations += 1
                    if observations == 1:
                        return MATCHING
                    if observations == 2:
                        control.pause()
                        paused.set()
                        return MATCHING
                    return READY

                def worker():
                    try:
                        with task_scope(control):
                            entry.wait_for_matching_overlay(bot)
                    except BaseException as exc:
                        errors.append(exc)

                with mock.patch.object(entry, "_observe", side_effect=observe), \
                        mock.patch.object(entry, "task_sleep", side_effect=lambda _: control.checkpoint()), \
                        mock.patch.object(entry.ClickUtils.pyautogui, "click") as click:
                    thread = threading.Thread(target=worker)
                    thread.start()
                    try:
                        self.assertTrue(paused.wait(1))
                        click.assert_not_called()
                        control.stop() if stop else control.resume()
                        thread.join(2)
                        self.assertFalse(thread.is_alive())
                        click.assert_not_called()
                        if stop:
                            self.assertEqual(len(errors), 1)
                            self.assertIsInstance(errors[0], TaskCancelled)
                        else:
                            self.assertEqual(errors, [])
                    finally:
                        control.stop()
                        thread.join(2)


if __name__ == "__main__":
    unittest.main()
