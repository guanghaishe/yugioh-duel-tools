import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from tests import test_rescue_duel as rescue_tests
from tests import test_post_duel_results as result_tests
from tests.test_rescue_duel import NO_BOSS, PAGE, READY, SUPPORT, PROJECT_ROOT
from constant import DuelConstants
from duel_module.RescueDuel import RescueDuel
from util import RescueDuelEntry as entry
from util.TaskControl import TaskCancelled, TaskControl, task_scope


RESCUE = entry.Observation(owner=True, activity_clear=True, summon=NO_BOSS.summon,
                          rescue=entry.Point(440, 990), scroll_anchor=entry.Point(200, 950))


class RotationTest(unittest.TestCase):
    def setUp(self):
        self.config = SimpleNamespace(rescue_duel_summons_per_rescue=3)
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        self.duel = RescueDuel(self.config, self.context)
        mock.patch.object(self.duel, "_wait_for_entry_overlay", return_value=False).start()
        self.remaining = 0
        self.battles_per_boss = 1
        self.mode = None
        self.actions = []
        mock.patch("duel_module.RescueDuel.ClickUtils.get_img_location", return_value=None).start()
        self.observe = mock.patch("duel_module.RescueDuel.observe_rescue_activity",
                                  side_effect=lambda duel, **kwargs: PAGE if self.remaining else NO_BOSS).start()
        self.select = mock.patch("duel_module.RescueDuel.select_rescue_entry", side_effect=self.select_owned).start()
        self.summon = mock.patch("duel_module.RescueDuel.summon_own_boss", side_effect=self.summon_owned).start()
        self.rescue = mock.patch("duel_module.RescueDuel.wait_for_rescue_entry", side_effect=self.select_rescue).start()
        self.before = mock.patch.object(self.duel, "before_duel").start()
        self.battle = mock.patch.object(self.duel, "in_duel").start()
        self.settle = mock.patch.object(self.duel, "after_duel", side_effect=self.settle_battle).start()
        self.addCleanup(mock.patch.stopall)

    def select_owned(self, duel, **options):
        self.assertTrue(options["required"])
        self.assertFalse(options["summon_if_absent"])
        self.assertGreater(self.remaining, 0)
        self.actions.append("own")
        self.mode = "own"
        return True

    def summon_owned(self, duel):
        self.assertEqual(self.remaining, 0)
        self.actions.append("summon")
        self.remaining = self.battles_per_boss
        return PAGE

    def select_rescue(self, duel):
        self.actions.append("rescue")
        self.mode = "rescue"

    def settle_battle(self):
        if self.mode == "own":
            self.remaining -= 1

    def test_x_three_two_cycles_and_one_battle_per_work(self):
        for index in range(9):
            self.duel.work()
            self.assertEqual(self.duel.completed_duels, index + 1)
            self.assertEqual(self.battle.call_count, index + 1)
        cycle = ["rescue", "summon", "own", "summon", "own", "summon", "own"]
        self.assertEqual(self.actions, cycle * 2 + ["rescue"])

    def test_x_one_two_cycles(self):
        self.duel.summons_per_rescue = 1
        for _ in range(5):
            self.duel.work()
        self.assertEqual(self.actions, ["rescue", "summon", "own", "rescue", "summon", "own", "rescue"])

    def test_startup_existing_multibattle_boss_is_completed_outside_batch(self):
        self.remaining = 2
        self.duel.work()
        self.assertEqual(self.duel.rotation_phase, "startup_owned")
        self.duel.work()
        self.assertEqual(self.duel.rotation_phase, "rescue")
        self.assertEqual(self.duel.completed_summons, 0)
        self.duel.work()
        self.duel.work()
        self.assertEqual(self.actions, ["own", "own", "rescue", "summon", "own"])
        self.assertEqual(self.duel.completed_summons, 1)

    def test_multibattle_new_boss_counts_once_after_positive_completion(self):
        self.battles_per_boss = 2
        self.duel.work()
        self.duel.work()
        self.assertEqual(self.duel.completed_summons, 0)
        self.assertTrue(self.duel._batch_boss_active)
        self.duel.work()
        self.assertEqual(self.duel.completed_summons, 1)
        self.summon.assert_called_once()
        self.assertEqual(self.actions, ["rescue", "summon", "own", "own"])

    def test_total_can_end_mid_batch_without_extra_battle(self):
        for _ in range(3):
            self.duel.work()
        self.assertEqual(self.duel.completed_duels, 3)
        self.assertEqual(self.duel.completed_summons, 2)
        self.assertEqual(self.duel.rotation_phase, "owned_batch")
        self.assertEqual(self.rescue.call_count, 1)
        self.assertEqual(self.battle.call_count, 3)

    def test_x_frozen_and_new_instance_resets(self):
        self.duel.work()
        self.config.rescue_duel_summons_per_rescue = 1
        self.duel.work()
        self.assertEqual(self.duel.summons_per_rescue, 3)
        fresh = RescueDuel(self.config, self.context)
        self.assertEqual(fresh.summons_per_rescue, 1)
        self.assertEqual(fresh.rotation_phase, "startup_owned")
        self.assertEqual((fresh.completed_duels, fresh.completed_summons), (0, 0))
        self.assertFalse(fresh._batch_boss_active)

    def test_failed_stages_never_commit_or_continue(self):
        for failing_stage in (self.before, self.battle, self.settle):
            with self.subTest(stage=failing_stage):
                self.context.duel_success_flag = True
                failing_stage.side_effect = lambda: setattr(self.context, "duel_success_flag", False)
                with self.assertRaises(entry.RescueEntryError):
                    self.duel.work()
                self.assertEqual(self.duel.rotation_phase, "startup_owned")
                self.assertEqual(self.duel.completed_duels, 0)
                self.assertEqual(self.duel.completed_summons, 0)
                failing_stage.side_effect = self.settle_battle if failing_stage is self.settle else None

    def test_failed_settlement_observation_does_not_commit_rescue(self):
        self.observe.side_effect = [NO_BOSS, entry.RescueEntryError("unknown settlement")]
        with self.assertRaises(entry.RescueEntryError):
            self.duel.work()
        self.assertEqual(self.duel.rotation_phase, "startup_owned")
        self.assertEqual(self.duel.completed_duels, 0)

    def test_boss_missing_upper_without_summon_evidence_does_not_count(self):
        self.duel.rotation_phase = "owned_batch"
        self.duel._batch_boss_active = True
        self.remaining = 1
        self.observe.side_effect = [PAGE, entry.RescueEntryError("no positive no-boss state")]
        with self.assertRaises(entry.RescueEntryError):
            self.duel.work()
        self.assertEqual(self.duel.completed_summons, 0)
        self.assertEqual(self.duel.completed_duels, 0)

    def test_summon_failure_no_other_item_or_rescue_fallback(self):
        self.duel.rotation_phase = "owned_batch"
        self.summon.side_effect = entry.RescueEntryError("许可不足")
        with self.assertRaisesRegex(entry.RescueEntryError, "许可不足"):
            self.duel.work()
        self.select.assert_not_called()
        self.rescue.assert_not_called()
        self.battle.assert_not_called()
        self.assertEqual(self.duel.completed_summons, 0)

    def test_exhaustion_continues_rescue_for_remaining_battles_without_more_summons(self):
        self.duel.rotation_phase = "owned_batch"
        self.duel.completed_summons = 2
        self.summon.side_effect = None
        self.summon.return_value = None
        for index in range(4):
            self.duel.work()
            self.assertEqual(self.duel.completed_duels, index + 1)
            self.assertEqual(self.duel.completed_summons, 2)
            self.assertEqual(self.duel.rotation_phase, "rescue_only")
            self.assertFalse(self.duel._batch_boss_active)
            self.assertTrue(self.context.duel_success_flag)
        self.summon.assert_called_once()
        self.select.assert_not_called()
        self.assertEqual(self.actions, ["rescue"] * 4)
        self.assertEqual(self.battle.call_count, 4)

    def test_new_run_rechecks_summoning_after_exhausted_run(self):
        self.duel.rotation_phase = "rescue_only"
        fresh = RescueDuel(self.config, self.context)
        self.assertEqual(fresh.rotation_phase, "startup_owned")
        self.assertEqual((fresh.completed_duels, fresh.completed_summons), (0, 0))

    def test_rescue_only_ignores_own_boss_appearing_during_later_rescues(self):
        self.duel.rotation_phase = "rescue_only"
        self.duel.completed_summons = 2
        self.remaining = 1
        for _ in range(2):
            self.duel.work()
        self.assertEqual(self.actions, ["rescue", "rescue"])
        self.assertEqual(self.duel.rotation_phase, "rescue_only")
        self.assertEqual(self.duel.completed_summons, 2)
        self.assertEqual(self.duel.completed_duels, 2)
        self.summon.assert_not_called()
        self.select.assert_not_called()

    def test_pending_matching_preserves_rescue_only_after_settlement(self):
        self.duel.rotation_phase = "rescue_only"
        self.context.rescue_matching_pending = True
        self.duel.work()
        self.assertEqual(self.duel.rotation_phase, "rescue_only")
        self.assertEqual(self.duel.completed_duels, 1)
        self.summon.assert_not_called()
        self.select.assert_not_called()
        self.rescue.assert_not_called()
        self.battle.assert_called_once()

    def test_exhaustion_does_not_count_battle_when_rescue_entry_fails(self):
        self.duel.rotation_phase = "owned_batch"
        self.summon.side_effect = None
        self.summon.return_value = None
        self.rescue.side_effect = entry.RescueEntryError("救援入口无法确认")
        with self.assertRaisesRegex(entry.RescueEntryError, "救援入口无法确认"):
            self.duel.work()
        self.assertFalse(self.context.duel_success_flag)
        self.assertEqual(self.duel.completed_duels, 0)
        self.assertEqual(self.duel.completed_summons, 0)
        self.battle.assert_not_called()
        self.select.assert_not_called()

    def test_cancelled_battle_does_not_commit(self):
        self.battle.side_effect = TaskCancelled
        with self.assertRaises(TaskCancelled):
            self.duel.work()
        self.assertEqual(self.duel.completed_duels, 0)
        self.assertEqual(self.duel.rotation_phase, "startup_owned")

    def test_existing_boss_observed_after_rescue_is_not_a_new_summon(self):
        self.duel.rotation_phase = "owned_batch"
        self.remaining = 1
        self.duel.work()
        self.summon.assert_not_called()
        self.assertEqual(self.duel.completed_summons, 0)
        self.assertEqual(self.duel.rotation_phase, "owned_batch")


class RescueWaitTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        self.duel = RescueDuel(None, self.context)
        self.observe = mock.patch.object(entry, "_observe").start()
        self.click = mock.patch.object(entry.ClickUtils.pyautogui, "click").start()
        self.scroll = mock.patch.object(entry.ClickUtils.pyautogui, "scroll").start()
        mock.patch.object(entry, "task_sleep").start()
        self.addCleanup(mock.patch.stopall)

    def test_fresh_repeated_clicks_continue_past_old_bounds(self):
        moved = entry.Observation(owner=True, activity_clear=True, rescue=entry.Point(500, 1000))
        self.observe.side_effect = [RESCUE] * 10 + [moved, READY]
        entry.wait_for_rescue_entry(self.duel)
        self.assertEqual(self.click.call_count, 11)
        self.assertEqual(self.click.call_args.args, moved.rescue)
        self.assertEqual(self.context.duel_loc, READY.ready)

    def test_matching_without_controls_waits_indefinitely_after_confirmed_input(self):
        self.observe.side_effect = [RESCUE] + [entry.Observation()] * 100 + [READY]
        entry.wait_for_rescue_entry(self.duel)
        self.click.assert_called_once()
        self.scroll.assert_not_called()
        self.assertEqual(self.context.duel_loc, READY.ready)

    def test_dialogue_and_ready_override_background_rescue_control(self):
        for progress in (entry.Observation(owner=True, activity_clear=True, rescue=RESCUE.rescue, dialogue=True),
                         entry.Observation(owner=True, activity_clear=True, rescue=RESCUE.rescue, ready=READY.ready)):
            with self.subTest(progress=progress):
                self.observe.return_value = progress
                entry.wait_for_rescue_entry(self.duel)
        self.click.assert_not_called()

    def test_unknown_before_rescue_is_not_an_unlimited_wait(self):
        self.observe.return_value = entry.Observation()
        with self.assertRaises(entry.RescueEntryError):
            entry.wait_for_rescue_entry(self.duel)
        self.click.assert_not_called()
        self.assertFalse(self.context.duel_success_flag)

    def test_support_overlay_capture_and_input_failures_stop(self):
        for tail in (SUPPORT, OSError("capture")):
            with self.subTest(tail=tail):
                self.click.reset_mock()
                self.observe.side_effect = [RESCUE, tail]
                with self.assertRaises(entry.RescueEntryError):
                    entry.wait_for_rescue_entry(self.duel)
                self.click.assert_called_once()
        self.click.reset_mock()
        self.click.side_effect = OSError("input")
        self.observe.side_effect = [RESCUE]
        with self.assertRaises(entry.RescueEntryError):
            entry.wait_for_rescue_entry(self.duel)
        self.click.assert_called_once()

    def test_pause_across_capture_or_input_reobserves_rescue_target(self):
        moved = entry.Observation(owner=True, activity_clear=True, rescue=entry.Point(500, 1000))
        for generations in ([0, 1], [0, 0, 1]):
            with self.subTest(generations=generations):
                self.click.reset_mock()
                self.observe.side_effect = [RESCUE, moved, READY]
                with mock.patch.object(entry, "checkpoint", side_effect=list(generations) + [1] * 12):
                    entry.wait_for_rescue_entry(self.duel)
                self.assertEqual(self.click.call_args.args, moved.rescue)
                self.click.assert_called_once()

    def test_matching_pause_resume_and_paused_stop_use_real_controller(self):
        for stop in (False, True):
            with self.subTest(stop=stop):
                control = TaskControl()
                paused = threading.Event()
                errors = []
                self.click.reset_mock()
                observations = 0

                def observe(**kwargs):
                    nonlocal observations
                    observations += 1
                    if observations == 1:
                        return RESCUE
                    if observations == 2:
                        control.pause()
                        paused.set()
                        return entry.Observation()
                    return READY

                def worker():
                    try:
                        with task_scope(control):
                            entry.wait_for_rescue_entry(self.duel)
                    except BaseException as exc:
                        errors.append(exc)

                self.observe.side_effect = observe
                thread = threading.Thread(target=worker)
                thread.start()
                try:
                    self.assertTrue(paused.wait(1))
                    self.click.assert_called_once()
                    if stop:
                        control.stop()
                    else:
                        control.resume()
                    thread.join(1)
                    self.assertFalse(thread.is_alive())
                    self.click.assert_called_once()
                    if stop:
                        self.assertEqual(len(errors), 1)
                        self.assertIsInstance(errors[0], TaskCancelled)
                    else:
                        self.assertEqual(errors, [])
                finally:
                    control.stop()
                    thread.join(1)

    def test_own_state_scrolls_up_only_on_confirmed_activity(self):
        hidden = entry.Observation(owner=True, activity_clear=True, scroll_anchor=RESCUE.scroll_anchor)
        self.observe.side_effect = [hidden, NO_BOSS]
        self.assertEqual(entry.observe_rescue_activity(self.duel), NO_BOSS)
        self.scroll.assert_called_once_with(5, x=200, y=950)
        self.click.assert_not_called()

    def test_rescue_search_scrolls_down_then_reobserves_button(self):
        hidden = entry.Observation(owner=True, activity_clear=True, scroll_anchor=RESCUE.scroll_anchor)
        self.observe.side_effect = [hidden, RESCUE, READY]
        entry.wait_for_rescue_entry(self.duel)
        self.scroll.assert_called_once_with(-5, x=200, y=950)
        self.assertEqual(self.click.call_args.args, RESCUE.rescue)

    def test_selector_can_report_no_boss_without_default_auto_summon(self):
        self.observe.return_value = NO_BOSS
        self.assertFalse(entry.select_rescue_entry(self.duel, required=True, summon_if_absent=False))
        self.click.assert_not_called()


class RescueNativeTargetTest(unittest.TestCase):
    def test_native_rescue_dialogue_ends_matching_without_another_entry_click(self):
        # Native capture after the manually submitted rescue input on 2026-10-23.
        # Keep it beside the tests so archiving the task cannot remove coverage.
        fixture = PROJECT_ROOT / "tests/fixtures/rescue_dialogue_physical.png"
        with Image.open(fixture).convert("RGB") as frame, \
                mock.patch.object(entry, "_locate", side_effect=rescue_tests.RescuePageDetectionTest.locate_template):
            self.assertEqual(frame.size, (1944, 1144))
            observation = entry.detect_entry(frame, origin=(37, 52), rescuing=True)
        self.assertTrue(observation.dialogue)
        self.assertTrue(observation.rescue_progressed)
        self.assertIsNone(observation.rescue)
        context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        duel = RescueDuel(None, context)
        with mock.patch.object(entry, "_observe", side_effect=[RESCUE, observation]), \
                mock.patch.object(entry.ClickUtils.pyautogui, "click") as click, \
                mock.patch.object(entry, "task_sleep"):
            entry.wait_for_rescue_entry(duel)
        click.assert_called_once()
        self.assertEqual(click.call_args.args, RESCUE.rescue)
        self.assertIsNone(context.duel_loc)

    def test_native_rescue_row_is_distinct_from_own_extra_entry_and_accepts_origin(self):
        fixture = PROJECT_ROOT / "tests/fixtures/rescue_rotation_physical.png"
        with Image.open(fixture).convert("RGB") as frame, \
                mock.patch.object(entry, "_locate", side_effect=rescue_tests.RescuePageDetectionTest.locate_template):
            observation = entry.detect_entry(frame, origin=(37, 52), rescuing=True)
        self.assertEqual(observation.upper, entry.Point(1009, 703))
        self.assertEqual(observation.rescue, entry.Point(1006, 1074))
        self.assertFalse(observation.rescue_progressed)

    def test_visible_section_without_rescue_button_does_not_click_own_extra(self):
        with Image.open(PROJECT_ROOT / "tests/fixtures/rescue_visible_section_native.png") as frame, \
                mock.patch.object(entry, "_locate", side_effect=rescue_tests.RescuePageDetectionTest.locate_template):
            observation = entry.detect_entry(frame, rescuing=True)
        self.assertIsNotNone(observation.upper)
        self.assertIsNone(observation.rescue)

    def test_ordinary_duel_suffix_in_lower_rescue_band_cannot_claim_progress(self):
        fixture = PROJECT_ROOT / "tests/fixtures/rescue_rotation_physical.png"
        with Image.open(fixture).convert("RGB") as frame:
            with Image.open(PROJECT_ROOT / DuelConstants.duel_logo_dir / "duel 03.png") as label:
                frame.paste(label, (1000, 1000))
            with mock.patch.object(entry, "_locate", side_effect=rescue_tests.RescuePageDetectionTest.locate_template):
                observation = entry.detect_entry(frame, rescuing=True)
        self.assertTrue(observation.owner)
        self.assertFalse(observation.rescue_progressed)
        self.assertIsNone(observation.ready)

    def test_explicit_auto_option_above_activity_can_claim_ready_progress(self):
        fixture = PROJECT_ROOT / "tests/fixtures/rescue_rotation_physical.png"
        with Image.open(fixture).convert("RGB") as frame:
            with Image.open(PROJECT_ROOT / DuelConstants.duel_logo_dir / "auto duel 01.png") as label:
                frame.paste(label, (850, 980))
            with mock.patch.object(entry, "_locate", side_effect=rescue_tests.RescuePageDetectionTest.locate_template):
                observation = entry.detect_entry(frame, rescuing=True)
        self.assertTrue(observation.owner)
        self.assertTrue(observation.rescue_progressed)
        self.assertIsNotNone(observation.ready)
        self.assertIsNone(observation.rescue)


class RescueSettlementTest(unittest.TestCase):
    locate_image = result_tests.PostDuelResultsTest.locate_image
    advance = result_tests.PostDuelResultsTest.advance
    click_background = result_tests.PostDuelResultsTest.click_background

    def setUp(self):
        result_tests.PostDuelResultsTest.setUp(self)
        self.duel = RescueDuel(SimpleNamespace(if_special_event_duel=False), self.context)
        self.duel._rotation_enabled = True
        mock.patch.object(self.duel, "_dismiss_appearance_popup").start()
        self.page = mock.patch("duel_module.RescueDuel.observe_rescue_page", side_effect=self.observe_page).start()
        mock.patch.object(entry, "_observe", side_effect=self.observe_page).start()
        mock.patch.object(entry, "task_sleep").start()
        self.raw_click = mock.patch.object(entry.ClickUtils.pyautogui, "click",
            side_effect=lambda *args, **kwargs: self.advance(self.hao_loc if self.state == "points" else self.next_loc)).start()

    def observe_page(self, **kwargs):
        if self.state in ("participants", "chests", "points"):
            return entry.Observation(results=True, result_action=entry.Point(460, 980),
                result_kind={"participants": "participants", "chests": "next", "points": "confirm"}[self.state])
        if self.state == "dialog":
            return entry.Observation(owner=True, activity_clear=True, upper=PAGE.upper, dialogue=True)
        return PAGE

    def test_result_overlays_drain_before_accepting_background_activity(self):
        self.duel.after_duel()
        self.assertEqual(self.actions, ["participants", "chests", "points"])
        self.assertEqual(self.state, "event")
        self.click_image.assert_not_called()
        self.assertEqual(self.duel.completed_duels, 0)

    def test_results_after_story_drained_before_activity_acceptance(self):
        self.state = "dialog"
        self.duel.after_duel()
        self.assertEqual(self.actions, ["dialog", "participants", "chests", "points"])
        self.assertEqual(self.state, "event")

    def test_persistent_results_fail_before_activity_observation(self):
        self.raw_click.side_effect = None
        self.click.side_effect = None
        self.click.return_value = True
        with self.assertRaises(RuntimeError):
            self.duel.after_duel()
        self.page.assert_not_called()
        self.assertFalse(self.context.duel_success_flag)

    def test_repeated_predicate_does_not_advance_counters(self):
        self.state = "event"
        for _ in range(5):
            self.assertTrue(self.duel._keep_post_duel_page())
        self.assertEqual(self.duel.completed_duels, 0)
        self.assertEqual(self.duel.completed_summons, 0)

    def test_event_dispatcher_default_does_not_keep_activity(self):
        self.duel._rotation_enabled = False
        self.assertFalse(self.duel._keep_post_duel_page())
        self.page.assert_not_called()

    def test_capture_error_stops_before_background_exit(self):
        self.state = "event"
        self.page.side_effect = OSError("capture")
        with self.assertRaises(OSError):
            self.duel.after_duel()
        self.assertFalse(self.context.duel_success_flag)
        self.click_image.assert_not_called()


if __name__ == "__main__":
    unittest.main()
