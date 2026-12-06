"""Optional one-row duel-disk use; all desktop input is mocked."""

from dataclasses import replace
from types import SimpleNamespace
import threading
import unittest
from unittest import mock

from PIL import Image

from tests import test_rescue_duel as fixtures
from duel_module.RescueDuel import RescueDuel
from util import RescueDuelEntry as entry
from util.TaskControl import TaskCancelled, TaskControl, task_scope


DISK = replace(fixtures.SUPPORT, duel_disk=True, duel_disk_use=entry.Point(466, 555))
DISABLED = replace(DISK, duel_disk_use=None, duel_disk_disabled=True)


class DuelDiskDetectionTest(unittest.TestCase):
    def setUp(self):
        self.frame = Image.open(fixtures.PROJECT_ROOT / 'tests/fixtures/rescue_duel_disk_native.png').convert('RGB')
        self.addCleanup(self.frame.close)
        self.enterContext(mock.patch.object(entry, '_locate',
                          side_effect=fixtures.RescuePageDetectionTest.locate_template))

    def test_supplied_native_available_disk_with_origin(self):
        result = entry.detect_entry(self.frame, origin=(37, 52))
        self.assertTrue(result.owner)
        self.assertTrue(result.support_items)
        self.assertTrue(result.duel_disk)
        self.assertEqual(result.close, entry.Point(461, 692))
        self.assertEqual(result.duel_disk_use, entry.Point(503, 607))
        self.assertFalse(result.duel_disk_disabled)
        self.assertIsNone(result.permit_use)
        self.assertIsNone(result.high_level_use)
        self.assertIsNone(result.upper)

    def test_gray_button_is_disabled_and_dark_button_is_unknown(self):
        for color, disabled in (((63, 63, 63), True), ((0, 0, 0), False)):
            with self.subTest(color=color):
                self.frame.paste(color, (375, 547, 420, 563))
                result = entry.detect_entry(self.frame)
                self.assertTrue(result.duel_disk)
                self.assertEqual(result.duel_disk_disabled, disabled)
                self.assertIsNone(result.duel_disk_use)

    def test_missing_or_misaligned_name_blocks_item_action(self):
        name = self.frame.crop((299, 439, 374, 464))
        self.addCleanup(name.close)
        self.frame.paste((18, 34, 49), (299, 439, 374, 464))
        for destination in (None, (500, 439), (299, 500)):
            with self.subTest(destination=destination):
                changed = self.frame.copy()
                self.addCleanup(changed.close)
                if destination:
                    changed.paste(name, destination)
                result = entry.detect_entry(changed)
                self.assertFalse(result.duel_disk)
                self.assertIsNone(result.duel_disk_use)
                self.assertFalse(result.duel_disk_disabled)

    def test_missing_header_close_or_use_blocks_item_action(self):
        for box in ((373, 391, 493, 424), (300, 600, 545, 680), (445, 544, 488, 566)):
            with self.subTest(box=box):
                changed = self.frame.copy()
                self.addCleanup(changed.close)
                changed.paste((0, 0, 0), box)
                result = entry.detect_entry(changed)
                self.assertIsNone(result.duel_disk_use)
                self.assertFalse(result.duel_disk_disabled)

    def test_two_row_summon_dialog_never_authorizes_disk(self):
        with Image.open(fixtures.PROJECT_ROOT / 'tests/fixtures/rescue_summon_items_native.png') as frame:
            for summoning in (False, True):
                result = entry.detect_entry(frame, summoning=summoning)
                self.assertFalse(result.duel_disk)
                self.assertIsNone(result.duel_disk_use)
                self.assertFalse(result.duel_disk_disabled)

    def test_prior_native_one_row_popup_is_compatible(self):
        with Image.open(fixtures.PROJECT_ROOT / 'tests/fixtures/rescue_support_items_native.jpg') as frame:
            result = entry.detect_entry(frame)
        self.assertTrue(result.duel_disk)
        self.assertEqual(result.duel_disk_use, entry.Point(450, 609))


class DuelDiskPolicyTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        self.bot = RescueDuel(SimpleNamespace(rescue_duel_use_duel_disk=True), self.context)
        self.observe = self.enterContext(mock.patch.object(entry, '_observe', return_value=fixtures.PAGE))
        self.click = self.enterContext(mock.patch.object(entry.ClickUtils.pyautogui, 'click'))
        self.enterContext(mock.patch.object(entry, 'task_sleep'))

    def select(self, enabled=True):
        return entry.select_rescue_entry(self.bot, required=True, use_duel_disk=enabled)

    def test_lower_probe_uses_one_disk_then_hands_ready_to_base(self):
        self.observe.side_effect = [fixtures.PAGE, fixtures.PAGE, DISK, DISK, fixtures.READY]
        self.assertTrue(self.select())
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [(441, 706), DISK.duel_disk_use])
        self.assertEqual(self.context.duel_loc, fixtures.READY.ready)

    def test_initial_popup_uses_disk_without_another_lower_probe(self):
        self.observe.side_effect = [DISK, DISK, fixtures.DIALOGUE]
        self.assertTrue(self.select())
        self.click.assert_called_once()
        self.assertEqual(self.click.call_args.args, DISK.duel_disk_use)

    def test_disabled_setting_and_default_selector_never_spend(self):
        for explicit in (True, False):
            with self.subTest(explicit=explicit):
                self.click.reset_mock()
                self.observe.side_effect = ([DISK, DISK] + [fixtures.PAGE] * entry.STATE_POLLS
                                            + [fixtures.PAGE, fixtures.DIALOGUE])
                if explicit:
                    self.assertTrue(self.select(enabled=False))
                else:
                    # Even a config enabled for panel runs cannot authorize
                    # spending via the default SpecialEvent entry call.
                    self.assertTrue(entry.select_rescue_entry(self.bot))
                self.assertEqual([call.args for call in self.click.call_args_list],
                                 [DISK.close, fixtures.PAGE.upper])

    def test_explicitly_disabled_disk_closes_then_enters_ordinary(self):
        self.observe.side_effect = ([DISABLED, DISABLED, DISABLED]
                                    + [fixtures.PAGE] * entry.STATE_POLLS
                                    + [fixtures.PAGE, fixtures.READY])
        self.assertTrue(self.select())
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [DISK.close, fixtures.PAGE.upper])

    def test_unknown_disk_availability_name_or_two_row_popup_never_spends(self):
        for observation in (replace(DISK, duel_disk_use=None), fixtures.SUPPORT, fixtures.PERMIT):
            with self.subTest(observation=observation):
                self.observe.return_value = replace(observation, owner=True)
                self.observe.side_effect = None
                with self.assertRaisesRegex(entry.RescueEntryError, '未确认决斗盘'):
                    self.select()
                self.click.assert_not_called()
                self.assertFalse(self.context.duel_success_flag)

    def test_partial_then_complete_popup_waits_without_background_input(self):
        self.observe.side_effect = [DISK, replace(DISK, duel_disk_use=None), DISK, fixtures.READY]
        self.assertTrue(self.select())
        self.click.assert_called_once()

    def test_repeated_popup_after_use_stops_without_replaying_use_or_fallback(self):
        self.observe.return_value = DISK
        with self.assertRaises(entry.RescueEntryError):
            self.select()
        self.click.assert_called_once()
        self.assertEqual(self.click.call_args.args, DISK.duel_disk_use)
        self.assertFalse(self.context.duel_success_flag)

    def test_same_activity_or_unknown_after_use_does_not_click_ordinary(self):
        for observation in (fixtures.PAGE, entry.Observation()):
            with self.subTest(observation=observation):
                self.click.reset_mock()
                self.observe.side_effect = [DISK, DISK] + [observation] * entry.STATE_POLLS
                with self.assertRaises(entry.RescueEntryError):
                    self.select()
                self.click.assert_called_once()
                self.assertEqual(self.click.call_args.args, DISK.duel_disk_use)

    def test_capture_and_input_errors_stop(self):
        self.observe.side_effect = OSError('capture failed')
        with self.assertRaises(entry.RescueEntryError):
            self.select()
        self.click.assert_not_called()
        self.observe.side_effect = None
        self.observe.return_value = DISK
        self.click.side_effect = OSError('input failed')
        with self.assertRaises(entry.RescueEntryError):
            self.select()
        self.click.assert_called_once()

    def test_unowned_initial_popup_cannot_authorize_use(self):
        self.observe.return_value = replace(DISK, owner=False)
        with self.assertRaises(entry.RescueEntryError):
            self.select()
        self.click.assert_not_called()

    def test_pause_reobserves_moved_use_and_stop_while_paused_sends_no_input(self):
        for stop in (False, True):
            with self.subTest(stop=stop):
                self.click.reset_mock()
                control = TaskControl()
                captured = threading.Event()
                outcomes = []
                moved = replace(DISK, duel_disk_use=entry.Point(530, 600))
                first = True

                def observe():
                    nonlocal first
                    if first:
                        first = False
                        control.pause()
                        captured.set()
                        return DISK
                    return fixtures.READY if self.click.called else moved

                def worker():
                    try:
                        with task_scope(control):
                            outcomes.append(entry._handle_support_items(use_duel_disk=True,
                                                                       rescue_confirmed=True))
                    except BaseException as exc:
                        outcomes.append(exc)

                self.observe.side_effect = observe
                thread = threading.Thread(target=worker)
                thread.start()
                try:
                    self.assertTrue(captured.wait(1))
                    self.click.assert_not_called()
                    control.stop() if stop else control.resume()
                    thread.join(2)
                    self.assertFalse(thread.is_alive())
                    if stop:
                        self.assertIsInstance(outcomes[0], TaskCancelled)
                        self.click.assert_not_called()
                    else:
                        self.assertEqual(outcomes, [fixtures.READY])
                        self.click.assert_called_once()
                        self.assertEqual(self.click.call_args.args, moved.duel_disk_use)
                finally:
                    control.stop()
                    thread.join(1)

    def test_stop_after_use_propagates_without_second_input(self):
        self.observe.return_value = DISK
        with mock.patch.object(entry, 'task_sleep', side_effect=TaskCancelled):
            with self.assertRaises(TaskCancelled):
                self.select()
        self.click.assert_called_once()

    def test_native_frame_drives_enabled_use_and_disabled_close(self):
        with Image.open(fixtures.PROJECT_ROOT / 'tests/fixtures/rescue_duel_disk_native.png') as frame, \
                mock.patch.object(entry, '_locate', side_effect=fixtures.RescuePageDetectionTest.locate_template):
            native = entry.detect_entry(frame)
        self.observe.side_effect = [native, native, fixtures.READY]
        self.assertTrue(self.select())
        self.assertEqual(self.click.call_args.args, (466, 555))

    def test_task_freezes_policy_and_only_panel_work_passes_it(self):
        config = SimpleNamespace(rescue_duel_use_duel_disk=True)
        bot = RescueDuel(config, self.context)
        config.rescue_duel_use_duel_disk = False
        with mock.patch('duel_module.RescueDuel.observe_rescue_activity', return_value=fixtures.PAGE), \
                mock.patch('duel_module.RescueDuel.select_rescue_entry', return_value=True) as select, \
                mock.patch('duel_module.RescueDuel.ClickUtils.get_img_location', return_value=None), \
                mock.patch.object(bot, '_wait_for_entry_overlay', return_value=False), \
                mock.patch.object(bot, 'before_duel'), mock.patch.object(bot, 'in_duel'), \
                mock.patch.object(bot, 'after_duel'):
            bot.work()
        self.assertTrue(select.call_args.kwargs['use_duel_disk'])
        self.assertFalse(RescueDuel(config, self.context).use_duel_disk)


if __name__ == '__main__':
    unittest.main()
