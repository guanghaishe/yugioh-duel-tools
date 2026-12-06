"""Native summon-resource regression and the one-spend/exhaustion contracts."""

from dataclasses import replace
from types import SimpleNamespace
import threading
import unittest
from unittest import mock

from PIL import Image, ImageDraw

from tests import test_rescue_duel as fixtures
from duel_module.RescueDuel import RescueDuel
from util import RescueDuelEntry as entry
from util.TaskControl import TaskCancelled, TaskControl, task_scope


HIGH_LEVEL = replace(fixtures.PERMIT, permit_use=None, permit_disabled=True,
              high_level_use=entry.Point(457, 518))
EXHAUSTED = replace(HIGH_LEVEL, high_level_use=None, summon_items_exhausted=True)


class SummonItemDetectionTest(unittest.TestCase):
    def setUp(self):
        self.frame = Image.open(fixtures.PROJECT_ROOT / 'tests/fixtures/rescue_summon_items_native.png').convert('RGB')
        self.addCleanup(self.frame.close)
        self.enterContext(mock.patch.object(entry, '_locate',
                          side_effect=fixtures.RescuePageDetectionTest.locate_template))

    def detect(self, **kwargs):
        return entry.detect_entry(self.frame, summoning=True, **kwargs)

    def body(self, row, color):
        x, y = {'high_level': (436, 507), 'permit': (418, 667)}[row]
        self.frame.paste(color, (x - 70, y + 3, x - 25, y + 19))

    def test_native_gray_permit_text_cannot_authorize_use_and_high_level_is_enabled(self):
        self.assertEqual(self.frame.size, (1368, 1115))
        result = self.detect(origin=(37, 52))
        self.assertTrue(result.owner)
        self.assertTrue(result.support_items)
        self.assertEqual(result.close, entry.Point(446, 814))
        self.assertIsNone(result.permit_use)
        self.assertTrue(result.permit_disabled)
        self.assertEqual(result.high_level_use, entry.Point(494, 570))
        self.assertFalse(result.summon_items_exhausted)
        self.assertIsNone(result.upper)

    def test_both_blue_preserves_ordinary_permit_priority(self):
        self.body('permit', (8, 48, 122))
        result = self.detect()
        self.assertEqual(result.permit_use, entry.Point(439, 678))
        self.assertIsNone(result.high_level_use)
        self.assertFalse(result.permit_disabled)
        self.assertFalse(result.summon_items_exhausted)

    def test_both_gray_positively_identifies_exhaustion(self):
        self.body('high_level', (63, 63, 63))
        result = self.detect()
        self.assertTrue(result.summon_items_exhausted)
        self.assertIsNone(result.high_level_use)
        self.assertIsNone(result.permit_use)

    def test_unknown_permit_or_high_level_never_means_exhaustion(self):
        for row in ('permit', 'high_level'):
            with self.subTest(row=row):
                self.body('high_level', (63, 63, 63))
                self.body('permit', (63, 63, 63))
                self.body(row, (0, 0, 0))
                result = self.detect()
                self.assertFalse(result.summon_items_exhausted)
                self.assertIsNone(result.high_level_use)
                self.assertIsNone(result.permit_use)

    def test_missing_row_header_or_close_never_authorizes_items(self):
        original = self.frame.copy()
        self.addCleanup(original.close)
        for box in ((436, 507, 479, 529), (418, 667, 461, 689),
                    (358, 382, 478, 415), (280, 725, 535, 800)):
            with self.subTest(box=box):
                self.frame.paste(original)
                self.frame.paste((0, 0, 0), box)
                result = self.detect()
                self.assertIsNone(result.permit_use)
                self.assertIsNone(result.high_level_use)
                self.assertFalse(result.summon_items_exhausted)

    def test_misaligned_upper_use_does_not_establish_two_rows(self):
        self.frame.paste((0, 0, 0), (436, 507, 479, 529))
        with Image.open(fixtures.PROJECT_ROOT / fixtures.RescueDuelConstants.use_img) as use:
            self.frame.paste(use, (500, 507))
        result = self.detect()
        self.assertIsNone(result.high_level_use)
        self.assertFalse(result.summon_items_exhausted)

    def test_item_actions_require_summoning_context_but_restart_can_close(self):
        result = entry.detect_entry(self.frame)
        self.assertIsNotNone(result.close)
        self.assertIsNone(result.high_level_use)
        self.assertIsNone(result.permit_use)
        self.assertFalse(result.summon_items_exhausted)

    def test_one_row_duel_disk_never_exposes_summon_item(self):
        with Image.open(fixtures.PROJECT_ROOT / 'tests/fixtures/rescue_support_items_native.jpg') as frame:
            result = entry.detect_entry(frame, summoning=True)
        self.assertTrue(result.support_items)
        self.assertIsNotNone(result.close)
        self.assertIsNone(result.permit_use)
        self.assertIsNone(result.high_level_use)
        self.assertFalse(result.summon_items_exhausted)

    def test_item_name_and_icon_can_change_without_changing_high_level_effect(self):
        self.frame.paste((18, 34, 49), (145, 425, 270, 545))
        self.frame.paste((18, 34, 49), (280, 425, 665, 458))
        self.assertEqual(self.detect().high_level_use, entry.Point(457, 518))
        ImageDraw.Draw(self.frame).text((285, 432), 'Other event summon item', fill=(255, 220, 0))
        self.assertEqual(self.detect().high_level_use, entry.Point(457, 518))

    def test_missing_or_misaligned_high_level_description_blocks_fallback_and_exhaustion(self):
        cue = self.frame.crop((284, 460, 350, 485))
        self.addCleanup(cue.close)
        self.frame.paste((18, 34, 49), (284, 460, 350, 485))
        for position in (None, (500, 460), (284, 580)):
            for state in ((8, 48, 122), (63, 63, 63)):
                with self.subTest(position=position, state=state):
                    if position is not None:
                        self.frame.paste(cue, position)
                    self.body('high_level', state)
                    result = self.detect()
                    self.assertIsNone(result.high_level_use)
                    self.assertFalse(result.summon_items_exhausted)

    def test_enabled_ordinary_permit_does_not_require_high_level_description(self):
        self.frame.paste((18, 34, 49), (284, 460, 350, 485))
        self.body('permit', (8, 48, 122))
        result = self.detect()
        self.assertEqual(result.permit_use, entry.Point(439, 678))
        self.assertIsNone(result.high_level_use)
        self.assertFalse(result.summon_items_exhausted)

    def test_clipped_generic_cue_band_does_not_break_visible_ordinary_permit(self):
        self.body('permit', (8, 48, 122))
        shifted = Image.new('RGB', self.frame.size)
        self.addCleanup(shifted.close)
        shifted.paste(self.frame, (-347, 0))
        locate = fixtures.RescuePageDetectionTest.locate_template

        def strict_locate(path, frame):
            if path == fixtures.RescueDuelConstants.high_level_summon_img:
                self.assertGreaterEqual(frame.width, 66)
                self.assertGreaterEqual(frame.height, 25)
            return locate(path, frame)

        with mock.patch.object(entry, '_locate', side_effect=strict_locate):
            result = entry.detect_entry(shifted, summoning=True)
        self.assertEqual(result.permit_use, entry.Point(92, 678))
        self.assertIsNone(result.high_level_use)
        self.assertFalse(result.summon_items_exhausted)


class SummonItemFlowTest(unittest.TestCase):
    def setUp(self):
        self.bot = RescueDuel(None, SimpleNamespace(duel_success_flag=True, duel_loc=None))
        self.observe = self.enterContext(mock.patch.object(entry, '_observe'))
        self.click = self.enterContext(mock.patch.object(entry.ClickUtils.pyautogui, 'click'))
        self.enterContext(mock.patch.object(entry, 'task_sleep'))

    def public_sequence(self, middle, tail):
        self.observe.side_effect = [fixtures.NO_BOSS] * 4 + [middle] + tail
        return entry.summon_own_boss(self.bot)

    def actions(self):
        return [call.args for call in self.click.call_args_list]

    def test_disabled_permits_use_high_level_once_then_appearance(self):
        self.assertEqual(self.public_sequence(HIGH_LEVEL, [fixtures.APPEARED, fixtures.PAGE]), fixtures.PAGE)
        self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon, HIGH_LEVEL.high_level_use, fixtures.APPEARED.appeared])

    def test_permit_still_has_priority_if_both_actions_are_present(self):
        both = replace(fixtures.PERMIT, high_level_use=HIGH_LEVEL.high_level_use)
        self.assertEqual(self.public_sequence(both, [fixtures.APPEARED, fixtures.PAGE]), fixtures.PAGE)
        self.assertEqual(self.actions()[1], fixtures.PERMIT.permit_use)

    def test_high_level_requires_positive_permit_disabled_evidence(self):
        unknown = replace(HIGH_LEVEL, permit_disabled=False)
        with self.assertRaises(entry.RescueEntryError):
            self.public_sequence(unknown, [unknown] * 18)
        self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon])

    def test_both_disabled_close_once_and_return_none_after_three_clean_frames(self):
        self.assertIsNone(self.public_sequence(EXHAUSTED, [fixtures.NO_BOSS] * 3))
        self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon, EXHAUSTED.close])
        self.assertTrue(self.bot.runtime_context.duel_success_flag)

    def test_exhaustion_final_observation_cannot_masquerade_as_successful_summon(self):
        self.observe.side_effect = ([fixtures.NO_BOSS, EXHAUSTED]
                                    + [entry.Observation()] * (entry.STATE_POLLS * 4 - 2)
                                    + [fixtures.PAGE])
        with self.assertRaisesRegex(entry.RescueEntryError, "物品耗尽关闭弹窗后的稳定活动页"):
            entry._summon_own_boss(allow_high_level=True)
        self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon, EXHAUSTED.close])

    def test_default_event_never_uses_high_level_or_exhaustion_fallback(self):
        for state in (HIGH_LEVEL, EXHAUSTED):
            with self.subTest(state=state):
                self.click.reset_mock()
                self.observe.side_effect = [fixtures.NO_BOSS] + [state] * 18
                with self.assertRaises(entry.RescueEntryError):
                    entry._summon_own_boss()
                self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon])

    def test_no_alternate_item_after_submitted_use_even_if_popup_persists(self):
        for first, later, expected in ((HIGH_LEVEL, fixtures.PERMIT, HIGH_LEVEL.high_level_use),
                                       (fixtures.PERMIT, HIGH_LEVEL, fixtures.PERMIT.permit_use)):
            with self.subTest(first=first):
                self.click.reset_mock()
                with self.assertRaises(entry.RescueEntryError):
                    self.public_sequence(first, [later] * 18)
                self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon, expected])

    def test_exhaustion_close_failure_or_unknown_page_remains_error(self):
        for failure in ('input', 'unknown', 'dimmed', 'persistent'):
            with self.subTest(failure=failure):
                self.click.reset_mock()
                self.bot.runtime_context.duel_success_flag = True
                self.click.side_effect = [None, OSError('input')] if failure == 'input' else None
                tail = {'input': fixtures.NO_BOSS, 'unknown': entry.Observation(),
                        'dimmed': replace(fixtures.NO_BOSS, activity_clear=False),
                        'persistent': EXHAUSTED}[failure]
                with self.assertRaises(entry.RescueEntryError):
                    self.public_sequence(EXHAUSTED, [tail] * 60)
                self.assertFalse(self.bot.runtime_context.duel_success_flag)
                self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon, EXHAUSTED.close])

    def test_late_result_after_high_level_use_does_not_repeat_spend(self):
        next_page = entry.Observation(results=True, result_action=entry.Point(460, 980), result_kind='next')
        self.assertEqual(self.public_sequence(HIGH_LEVEL, [next_page] * 2 + [fixtures.APPEARED] * 3
                                             + [fixtures.PAGE]), fixtures.PAGE)
        self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon, HIGH_LEVEL.high_level_use,
                                         next_page.result_action, fixtures.APPEARED.appeared])

    def test_late_results_before_use_can_resume_the_high_level_dialog(self):
        next_page = entry.Observation(results=True, result_action=entry.Point(460, 980), result_kind='next')
        self.assertEqual(self.public_sequence(next_page, [next_page] + [HIGH_LEVEL] * 3
                                             + [fixtures.APPEARED, fixtures.PAGE]), fixtures.PAGE)
        self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon, next_page.result_action,
                                         HIGH_LEVEL.high_level_use, fixtures.APPEARED.appeared])

    def test_late_result_after_exhaustion_close_is_drained_without_another_close(self):
        next_page = entry.Observation(results=True, result_action=entry.Point(460, 980), result_kind='next')
        self.assertIsNone(self.public_sequence(EXHAUSTED, [fixtures.NO_BOSS] * 2
                                              + [next_page] * 2 + [fixtures.NO_BOSS] * 5))
        self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon, EXHAUSTED.close,
                                         next_page.result_action])

    def test_pause_between_final_guard_and_item_input_reobserves_coordinates(self):
        for state, field, tail in ((HIGH_LEVEL, 'high_level_use', [fixtures.PAGE]),
                                   (EXHAUSTED, 'close', [fixtures.NO_BOSS] * 3)):
            with self.subTest(field=field):
                self.click.reset_mock()
                moved = replace(state, **{field: entry.Point(600, 700)})
                self.observe.side_effect = [fixtures.NO_BOSS, state, moved] + tail
                # Open capture/input: 3 guards. Old item capture: 2 guards,
                # then a pause generation changes immediately before input.
                with mock.patch.object(entry, 'checkpoint', side_effect=[0] * 5 + [1] * 30):
                    entry._summon_own_boss(allow_high_level=True)
                self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon, (600, 700)])

    def test_restart_closes_owned_popup_then_observes_without_spending(self):
        opened = replace(EXHAUSTED, owner=True)
        self.observe.side_effect = [opened] + [fixtures.NO_BOSS] * 3
        self.assertEqual(entry.observe_rescue_activity(self.bot), fixtures.NO_BOSS)
        self.assertEqual(self.actions(), [opened.close])

    def test_restart_does_not_repeat_close_or_click_unknown_popup(self):
        for state, expected in ((replace(EXHAUSTED, owner=True), [EXHAUSTED.close]),
                                (replace(EXHAUSTED, owner=True, close=None), []),
                                (EXHAUSTED, [])):
            with self.subTest(state=state):
                self.click.reset_mock()
                self.observe.side_effect = None
                self.observe.return_value = state
                with self.assertRaises(entry.RescueEntryError):
                    entry.observe_rescue_activity(self.bot)
                self.assertEqual(self.actions(), expected)

    def test_pause_relocates_high_level_and_exhaustion_close_and_stop_prevents_input(self):
        for state, field in ((HIGH_LEVEL, 'high_level_use'), (EXHAUSTED, 'close')):
            for stop in (False, True):
                with self.subTest(field=field, stop=stop):
                    control = TaskControl()
                    captured = threading.Event()
                    errors = []
                    count = 0
                    moved = replace(state, **{field: entry.Point(600, 700)})
                    self.click.reset_mock()
                    self.click.side_effect = None

                    def observe(**kwargs):
                        nonlocal count
                        count += 1
                        if count <= 4:
                            return fixtures.NO_BOSS
                        if count == 5:
                            control.pause()
                            captured.set()
                            return state
                        if count == 6:
                            return moved
                        return fixtures.PAGE if field == 'high_level_use' else fixtures.NO_BOSS

                    def worker():
                        try:
                            with task_scope(control):
                                entry.summon_own_boss(self.bot)
                        except BaseException as exc:
                            errors.append(exc)

                    self.observe.side_effect = observe
                    thread = threading.Thread(target=worker)
                    thread.start()
                    try:
                        self.assertTrue(captured.wait(1))
                        self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon])
                        control.stop() if stop else control.resume()
                        thread.join(1)
                        self.assertFalse(thread.is_alive())
                        if stop:
                            self.assertEqual(len(errors), 1)
                            self.assertIsInstance(errors[0], TaskCancelled)
                            self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon])
                        else:
                            self.assertEqual(errors, [])
                            self.assertEqual(self.actions(), [fixtures.NO_BOSS.summon, (600, 700)])
                    finally:
                        control.stop()
                        thread.join(1)


if __name__ == '__main__':
    unittest.main()
