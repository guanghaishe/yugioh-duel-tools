"""Unmet summon conditions are a normal continuous-assistance activity state."""

from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest import mock

from PIL import Image, ImageEnhance

from tests import test_rescue_duel as fixtures
from constant import CommonConstants, RescueDuelConstants
from duel_module.RescueDuel import RescueDuel
from util import RescueDuelEntry as entry
from util.TaskControl import TaskCancelled


UNAVAILABLE = entry.Observation(owner=True, activity_clear=True, summon_unavailable=True,
                                rescue=entry.Point(440, 863), scroll_anchor=entry.Point(440, 863))
RESULT = entry.Observation(results=True, result_action=entry.Point(440, 980), result_kind="next")


class UnavailableDetectionTest(unittest.TestCase):
    def setUp(self):
        self.frame = Image.open(fixtures.PROJECT_ROOT / "tests/fixtures/rescue_summon_unavailable_native.png").convert("RGB")
        self.addCleanup(self.frame.close)
        self.enterContext(mock.patch.object(entry, "_locate",
                          side_effect=fixtures.RescuePageDetectionTest.locate_template))

    def detect(self, **kwargs):
        return entry.detect_entry(self.frame, rescuing=True, **kwargs)

    def test_native_multiple_rows_and_nonzero_origin(self):
        result = self.detect(origin=(37, 52))
        self.assertEqual(self.frame.size, (1403, 1151))
        self.assertTrue(result.owner)
        self.assertTrue(result.activity_clear)
        self.assertTrue(result.summon_unavailable)
        self.assertTrue(result.activity_state_known)
        self.assertIsNone(result.upper)
        self.assertIsNone(result.summon)
        self.assertEqual(result.rescue, entry.Point(477, 915))

    def test_masked_or_misaligned_instruction_is_unknown(self):
        original = self.frame.copy()
        self.addCleanup(original.close)
        for shift in (None, (0, 90), (250, 0)):
            with self.subTest(shift=shift):
                self.frame.paste(original)
                cue = self.frame.crop((258, 543, 397, 570))
                self.frame.paste((0, 0, 0), (258, 543, 397, 570))
                if shift is not None:
                    self.frame.paste(cue, (258 + shift[0], 543 + shift[1]))
                result = self.detect()
                self.assertTrue(result.owner)
                self.assertFalse(result.summon_unavailable)
                self.assertFalse(result.activity_state_known)

    def test_cue_alone_or_only_second_rescue_row_does_not_establish_state(self):
        # Mask first row: matching the next row shifts the expected instruction
        # band down90+ pixels, so off-viewport/missing controls are not absence.
        self.frame.paste((0, 0, 0), (385, 840, 490, 885))
        self.assertFalse(self.detect().summon_unavailable)
        self.frame.paste((0, 0, 0), (150, 760, 730, 1060))
        self.assertFalse(self.detect().summon_unavailable)

    def test_dimmed_cue_or_page_cannot_finish_settlement(self):
        cue = self.frame.crop((258, 543, 397, 570))
        self.frame.paste(ImageEnhance.Brightness(cue).enhance(0.2), (258, 543))
        self.assertTrue(self.detect().activity_clear)
        self.assertFalse(self.detect().summon_unavailable)
        self.frame.paste(ImageEnhance.Brightness(self.frame).enhance(0.2))
        result = self.detect()
        self.assertFalse(result.activity_clear)
        self.assertFalse(result.summon_unavailable)

    def test_section_anchor_uses_its_own_geometry(self):
        section = fixtures.RescuePageDetectionTest.locate_template(
            RescueDuelConstants.rescue_section_header_img, self.frame)
        with mock.patch.object(entry, "_visible_rescue_section", return_value=section):
            self.assertTrue(self.detect().summon_unavailable)

    def test_own_or_summon_control_and_foreground_take_priority(self):
        original_locate = fixtures.RescuePageDetectionTest.locate_template
        for path in (RescueDuelConstants.duel_img, RescueDuelConstants.appear_immediately_img,
                     CommonConstants.next_step_img, RescueDuelConstants.support_items_header_img):
            def locate(image_path, frame):
                if image_path == path:
                    return SimpleNamespace(left=140, top=30, width=47, height=29)
                return original_locate(image_path, frame)
            with self.subTest(path=path), mock.patch.object(entry, "_locate", side_effect=locate):
                self.assertFalse(self.detect().summon_unavailable)
        with mock.patch.object(entry, "_matching_overlay", return_value=True):
            self.assertFalse(self.detect().summon_unavailable)


class UnavailableActivityTest(unittest.TestCase):
    def setUp(self):
        self.bot = RescueDuel(None, SimpleNamespace(duel_success_flag=True, duel_loc=None))
        self.observe = self.enterContext(mock.patch.object(entry, "_observe", return_value=UNAVAILABLE))
        self.click = self.enterContext(mock.patch.object(entry.ClickUtils.pyautogui, "click"))
        self.scroll = self.enterContext(mock.patch.object(entry.ClickUtils.pyautogui, "scroll"))
        self.enterContext(mock.patch.object(entry, "task_sleep"))

    def test_stable_activity_and_settlement_without_scroll_or_background_input(self):
        self.assertEqual(entry.observe_rescue_activity(self.bot, stable_polls=3), UNAVAILABLE)
        self.assertEqual(self.observe.call_count, 3)
        self.observe.reset_mock()
        result = entry.settle_rescue_results(self.bot, entry.SettlementProgress(), wait_for_completion=True)
        self.assertEqual(result, UNAVAILABLE)
        self.assertEqual(self.observe.call_count, 3)
        self.click.assert_not_called()
        self.scroll.assert_not_called()

    def test_late_result_resets_clean_streak(self):
        self.observe.side_effect = [UNAVAILABLE, RESULT, UNAVAILABLE, UNAVAILABLE, UNAVAILABLE]
        progress = entry.SettlementProgress()
        self.assertEqual(entry.settle_rescue_results(self.bot, progress, wait_for_completion=True), UNAVAILABLE)
        self.assertEqual(self.observe.call_count, 5)
        self.click.assert_called_once_with(440, 980, clicks=1, interval=0.2, duration=0.2, button="left")
        self.assertEqual(progress.actions, 1)

    def test_own_recovery_and_keep_page_accept_state(self):
        self.observe.side_effect = [RESULT, UNAVAILABLE, UNAVAILABLE, UNAVAILABLE]
        self.assertEqual(entry._owned_observation()[1], UNAVAILABLE)
        self.observe.side_effect = None
        self.bot._rotation_enabled = True
        with mock.patch.object(self.bot, "_dismiss_post_duel_results"):
            self.assertTrue(self.bot._keep_post_duel_page())

    def test_public_summon_preflight_and_race_do_not_spend(self):
        self.assertIsNone(entry.summon_own_boss(self.bot))
        self.assertIsNone(entry._summon_own_boss(allow_high_level=True))
        self.click.assert_not_called()
        with self.assertRaises(entry.RescueEntryError):
            entry._summon_own_boss()
        self.click.assert_not_called()

    def test_unavailable_after_use_still_cannot_repeat_or_disguise_failed_summon(self):
        self.observe.side_effect = [fixtures.NO_BOSS, fixtures.PERMIT] + [UNAVAILABLE] * 30
        with self.assertRaises(entry.RescueEntryError):
            entry._summon_own_boss(allow_high_level=True)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon, fixtures.PERMIT.permit_use])

    def test_exhausted_close_can_return_to_stable_unavailable_page(self):
        exhausted = replace(fixtures.PERMIT, permit_use=None, permit_disabled=True,
                            summon_items_exhausted=True)
        self.observe.side_effect = [fixtures.NO_BOSS, exhausted] + [UNAVAILABLE] * 3
        self.assertIsNone(entry._summon_own_boss(allow_high_level=True))
        self.assertEqual(self.observe.call_count, 5)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon, exhausted.close])
        self.scroll.assert_not_called()

    def test_rescue_repeated_clicks_then_ready(self):
        self.observe.side_effect = [UNAVAILABLE] * 12 + [fixtures.READY]
        entry.wait_for_rescue_entry(self.bot)
        self.assertEqual(self.click.call_count, 12)
        self.assertEqual(self.bot.runtime_context.duel_loc, fixtures.READY.ready)

    def test_pause_generation_discards_old_rescue_coordinate(self):
        moved = replace(UNAVAILABLE, rescue=entry.Point(470, 900))
        with mock.patch.object(entry, "_stable_observation", side_effect=[(0, UNAVAILABLE), (1, moved), (1, fixtures.READY)]), \
                mock.patch.object(entry, "checkpoint", side_effect=[1, 1]):
            entry.wait_for_rescue_entry(self.bot)
        self.assertEqual(self.click.call_args.args, moved.rescue)
        self.click.assert_called_once()

    def test_stop_interrupts_rescue_wait_without_later_inputs(self):
        with mock.patch.object(entry, "task_sleep", side_effect=TaskCancelled):
            with self.assertRaises(TaskCancelled):
                entry.wait_for_rescue_entry(self.bot)
        self.click.assert_called_once()


class UnavailableRotationTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        self.bot = RescueDuel(SimpleNamespace(rescue_duel_summons_per_rescue=7), self.context)
        self.enterContext(mock.patch.object(self.bot, "_wait_for_entry_overlay", return_value=False))
        self.enterContext(mock.patch("duel_module.RescueDuel.ClickUtils.get_img_location", return_value=None))
        self.observe = self.enterContext(mock.patch("duel_module.RescueDuel.observe_rescue_activity", return_value=UNAVAILABLE))
        self.summon = self.enterContext(mock.patch("duel_module.RescueDuel.summon_own_boss"))
        self.own = self.enterContext(mock.patch("duel_module.RescueDuel.select_rescue_entry", return_value=True))
        self.rescue = self.enterContext(mock.patch("duel_module.RescueDuel.wait_for_rescue_entry"))
        self.enterContext(mock.patch.object(self.bot, "before_duel"))
        self.battle = self.enterContext(mock.patch.object(self.bot, "in_duel"))
        self.settle = self.enterContext(mock.patch.object(self.bot, "after_duel"))

    def test_startup_and_prebattle_batch_switch_to_continuous_rescue(self):
        for phase in ("startup_owned", "owned_batch", "rescue"):
            with self.subTest(phase=phase):
                self.bot.rotation_phase = phase
                self.bot._batch_boss_active = True
                self.bot.work()
                self.assertEqual(self.bot.rotation_phase, "rescue_only")
                self.assertFalse(self.bot._batch_boss_active)
        self.assertEqual(self.bot.completed_duels, 3)
        self.assertEqual(self.bot.completed_summons, 0)
        self.assertEqual(self.rescue.call_count, 3)
        self.summon.assert_not_called()
        self.own.assert_not_called()

    def test_run_remains_rescue_only_and_new_instance_resets(self):
        self.bot.work()
        self.observe.return_value = fixtures.NO_BOSS
        self.bot.work()
        self.bot.work()
        self.assertEqual(self.bot.completed_duels, 3)
        self.assertEqual(self.bot.rotation_phase, "rescue_only")
        self.summon.assert_not_called()
        self.own.assert_not_called()
        self.assertEqual(RescueDuel(None, self.context).rotation_phase, "startup_owned")

    def test_owned_completion_counts_new_boss_once_but_not_startup_boss(self):
        for phase, expected in (("startup_owned", 0), ("owned_batch", 1)):
            with self.subTest(phase=phase):
                self.bot.rotation_phase = phase
                self.bot.completed_summons = 0
                self.bot._batch_boss_active = phase == "owned_batch"
                self.observe.side_effect = [fixtures.PAGE, UNAVAILABLE]
                self.bot.work()
                self.assertEqual(self.bot.completed_summons, expected)
                self.assertEqual(self.bot.rotation_phase, "rescue_only")
                self.assertFalse(self.bot._batch_boss_active)
        self.summon.assert_not_called()
        self.assertEqual(self.own.call_count, 2)

    def test_rescue_settles_into_unavailable_without_owned_batch(self):
        self.bot.rotation_phase = "rescue"
        self.observe.side_effect = [fixtures.NO_BOSS, UNAVAILABLE]
        self.bot.work()
        self.assertEqual(self.bot.rotation_phase, "rescue_only")
        self.assertEqual(self.bot.completed_duels, 1)
        self.summon.assert_not_called()

    def test_failed_settlement_never_counts(self):
        self.observe.side_effect = [UNAVAILABLE, entry.RescueEntryError("unknown result")]
        with self.assertRaises(entry.RescueEntryError):
            self.bot.work()
        self.assertEqual(self.bot.completed_duels, 0)
        self.assertEqual(self.bot.completed_summons, 0)
        self.assertFalse(self.context.duel_success_flag)


if __name__ == "__main__":
    unittest.main()
