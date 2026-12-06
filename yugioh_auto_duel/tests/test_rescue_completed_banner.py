import unittest
import threading
from dataclasses import replace
from types import SimpleNamespace
from unittest import mock

from PIL import Image
from tests import test_rescue_duel as fixtures
from duel_module.RescueDuel import RescueDuel
from util import RescueDuelEntry as entry
from util.TaskControl import TaskCancelled, TaskControl, task_scope
from constant import CommonConstants, RescueDuelConstants


FIXTURE = fixtures.PROJECT_ROOT / 'tests/fixtures/rescue_completed_banner_native.png'


def native_banner(origin=(0, 0), *, raid=False):
    path = FIXTURE if not raid else fixtures.PROJECT_ROOT / 'tests/fixtures/rescue_completed_raid_native.png'
    with Image.open(path).convert('RGB') as frame, \
            mock.patch.object(entry, '_locate', side_effect=fixtures.RescuePageDetectionTest.locate_template):
        return entry.detect_entry(frame, origin=origin, rescuing=True)


class CompletedBannerDetectionTest(unittest.TestCase):
    def test_native_banner_precedes_all_background_and_accepts_origin(self):
        cases = [(FIXTURE, (1334, 1083), 'completed_rescue', entry.Point(418, 537)),
                 (fixtures.PROJECT_ROOT / 'tests/fixtures/rescue_completed_raid_native.png',
                  (1944, 1144), 'completed_raid', entry.Point(1018, 570))]
        for path, size, kind, point in cases:
            with self.subTest(kind=kind), Image.open(path).convert('RGB') as frame, \
                    mock.patch.object(entry, '_locate', side_effect=fixtures.RescuePageDetectionTest.locate_template):
                self.assertEqual(frame.size, size)
                for flags in ({}, {'rescuing': True}, {'summoning': True}):
                    observation = entry.detect_entry(frame, origin=(37, 52), **flags)
                    self.assertTrue(observation.results)
                    self.assertEqual(observation.result_kind, kind)
                    self.assertEqual(observation.result_action, point)
                    self.assertFalse(observation.activity_clear)
                    self.assertIsNone(observation.summon)
                    self.assertIsNone(observation.upper)
                    self.assertIsNone(observation.rescue)

    def test_banner_wins_over_a_simultaneously_visible_next(self):
        for filename, kind in [('rescue_completed_banner_native.png', 'completed_rescue'),
                               ('rescue_completed_raid_native.png', 'completed_raid')]:
            with self.subTest(kind=kind), \
                    Image.open(fixtures.PROJECT_ROOT / 'tests/fixtures' / filename).convert('RGB') as frame, \
                    Image.open(fixtures.PROJECT_ROOT / CommonConstants.next_step_img) as next_image, \
                    mock.patch.object(entry, '_locate', side_effect=fixtures.RescuePageDetectionTest.locate_template):
                frame.paste(next_image, (350, 1000))
                self.assertIsNotNone(entry._locate(CommonConstants.next_step_img, frame))
                self.assertEqual(entry.detect_entry(frame, rescuing=True).result_kind, kind)
                other = (RescueDuelConstants.completed_raid_banner_img if kind == 'completed_rescue'
                         else RescueDuelConstants.completed_rescue_banner_img)
                self.assertIsNone(entry._locate(other, frame))

    def test_other_native_states_and_appeared_text_do_not_become_banner_actions(self):
        filenames = ['rescue_participants_after_rescue_native.png', 'rescue_participants_late_native.png',
                     'rescue_matching_overlay_native.png', 'rescue_visible_section_native.png',
                     'rescue_rotation_physical.png', 'rescue_support_items_native.jpg',
                     'rescue_direct_summon_appeared_native.png']
        with mock.patch.object(entry, '_locate', side_effect=fixtures.RescuePageDetectionTest.locate_template):
            for filename in filenames:
                with self.subTest(filename=filename), \
                        Image.open(fixtures.PROJECT_ROOT / 'tests/fixtures' / filename).convert('RGB') as frame:
                    self.assertNotIn(entry.detect_entry(frame, rescuing=True).result_kind,
                                     ('completed_rescue', 'completed_raid'))
            frame = Image.new('RGB', (1400, 1100))
            with Image.open(fixtures.PROJECT_ROOT / RescueDuelConstants.appeared_img) as appeared:
                frame.paste(appeared, (400, 450))
            observation = entry.detect_entry(frame, summoning=True)
            self.assertIsNotNone(observation.appeared)
            self.assertFalse(observation.results)
            self.assertFalse(entry.detect_entry(Image.new('RGB', (1400, 1100)), rescuing=True).results)


class CompletedBannerRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.banner = native_banner()
        self.bot = RescueDuel(None, SimpleNamespace(duel_success_flag=True, duel_loc=None))
        self.observe = self.enterContext(mock.patch.object(entry, '_observe'))
        self.click = self.enterContext(mock.patch.object(entry.ClickUtils.pyautogui, 'click'))
        self.enterContext(mock.patch.object(entry, 'task_sleep'))

    def test_persistent_banner_stops_after_shared_ten_actions(self):
        for banner in (self.banner, native_banner(raid=True)):
            with self.subTest(kind=banner.result_kind):
                self.bot.runtime_context.duel_success_flag = True
                self.click.reset_mock()
                self.observe.return_value = banner
                progress = entry.SettlementProgress()
                with self.assertRaises(entry.RescueEntryError):
                    entry.settle_rescue_results(self.bot, progress, wait_for_completion=True)
                self.assertEqual(progress.actions, 10)
                self.assertEqual(self.click.call_count, 10)
                self.assertEqual([call.args for call in self.click.call_args_list], [banner.result_action] * 10)
                self.assertFalse(self.bot.runtime_context.duel_success_flag)

    def test_banner_shares_budget_with_prior_next_and_good_across_calls(self):
        progress = entry.SettlementProgress(actions=9)
        self.observe.side_effect = [self.banner, fixtures.NO_BOSS]
        entry.settle_rescue_results(self.bot, progress)
        self.assertEqual(progress.actions, 10)
        self.observe.side_effect = [native_banner(raid=True)]
        with self.assertRaises(entry.RescueEntryError):
            entry.settle_rescue_results(self.bot, progress)
        self.click.assert_called_once()

    def test_capture_and_banner_click_failures_stop_without_completion(self):
        for failure in ('capture', 'input'):
            with self.subTest(failure=failure):
                self.bot.runtime_context.duel_success_flag = True
                self.click.reset_mock()
                self.observe.side_effect = OSError('capture failed') if failure == 'capture' else None
                self.observe.return_value = self.banner
                self.click.side_effect = OSError('input failed') if failure == 'input' else None
                progress = entry.SettlementProgress()
                with self.assertRaises(entry.RescueEntryError):
                    entry.settle_rescue_results(self.bot, progress, wait_for_completion=True)
                self.assertFalse(self.bot.runtime_context.duel_success_flag)
                self.assertEqual(progress.actions, 0)
                self.assertEqual(self.bot.completed_duels, 0)

    def test_banner_after_summon_open_is_completed_before_a_single_permit_use(self):
        scene = 'activity'
        opens = 0
        clean_after_banner = 0
        banner_dismissed = False

        def observe(**kwargs):
            nonlocal clean_after_banner
            if scene == 'activity' and banner_dismissed:
                clean_after_banner += 1
            return {'activity': fixtures.NO_BOSS, 'banner': self.banner,
                    'permit': fixtures.PERMIT, 'appeared': fixtures.APPEARED,
                    'page': fixtures.PAGE}[scene]

        def click(*point, **kwargs):
            nonlocal scene, opens, banner_dismissed
            if scene == 'activity':
                self.assertEqual(point, fixtures.NO_BOSS.summon)
                opens += 1
                if opens == 1:
                    scene = 'banner'
                else:
                    self.assertTrue(banner_dismissed)
                    self.assertGreaterEqual(clean_after_banner, entry.SETTLEMENT_CLEAN_POLLS)
                    scene = 'permit'
            elif scene == 'banner':
                self.assertEqual(point, self.banner.result_action)
                banner_dismissed = True
                scene = 'activity'
            elif scene == 'permit':
                self.assertEqual(point, fixtures.PERMIT.permit_use)
                scene = 'appeared'
            elif scene == 'appeared':
                self.assertEqual(point, fixtures.APPEARED.appeared)
                scene = 'page'
            else:
                self.fail('Unexpected input after summon completion')

        self.observe.side_effect = observe
        self.click.side_effect = click
        self.assertEqual(entry.summon_own_boss(self.bot), fixtures.PAGE)
        self.assertEqual(opens, 2)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon, self.banner.result_action, fixtures.NO_BOSS.summon,
                          fixtures.PERMIT.permit_use, fixtures.APPEARED.appeared])

    def test_unknown_dimmed_page_without_banner_does_not_authorize_an_input(self):
        self.observe.return_value = replace(fixtures.NO_BOSS, activity_clear=False)
        with mock.patch.object(entry.ClickUtils.pyautogui, 'scroll') as scroll:
            with self.assertRaises(entry.RescueEntryError):
                entry.settle_rescue_results(self.bot, entry.SettlementProgress(), wait_for_completion=True)
        self.click.assert_not_called()
        scroll.assert_not_called()

    def test_real_pause_relocates_banner_or_paused_stop_keeps_all_input_blocked(self):
        for stop, raid in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(stop=stop, raid=raid):
                control = TaskControl()
                captured = threading.Event()
                errors = []
                polls = 0
                clicked = False
                banner = native_banner(raid=True) if raid else self.banner
                moved = replace(banner, result_action=entry.Point(481, 585))
                self.click.reset_mock()

                def observe(**kwargs):
                    nonlocal polls
                    polls += 1
                    if polls == 1:
                        control.pause()
                        captured.set()
                        return banner
                    return fixtures.NO_BOSS if clicked else moved

                def click(*point, **kwargs):
                    nonlocal clicked
                    self.assertEqual(point, moved.result_action)
                    clicked = True

                def worker():
                    try:
                        with task_scope(control):
                            entry.settle_rescue_results(self.bot, entry.SettlementProgress(), wait_for_completion=True)
                    except BaseException as exc:
                        errors.append(exc)

                self.observe.side_effect = observe
                self.click.side_effect = click
                thread = threading.Thread(target=worker)
                thread.start()
                try:
                    self.assertTrue(captured.wait(1))
                    self.click.assert_not_called()
                    control.stop() if stop else control.resume()
                    thread.join(2)
                    self.assertFalse(thread.is_alive())
                    if stop:
                        self.click.assert_not_called()
                        self.assertEqual(len(errors), 1)
                        self.assertIsInstance(errors[0], TaskCancelled)
                    else:
                        self.assertEqual(errors, [])
                        self.click.assert_called_once()
                        self.assertEqual(self.click.call_args.args, moved.result_action)
                finally:
                    control.stop()
                    thread.join(2)


class CompletedBannerFlowTest(unittest.TestCase):
    def run_flow(self, *, raid=False, include_points=False):
        banner = native_banner(raid=raid)
        bot = RescueDuel(SimpleNamespace(rescue_duel_summons_per_rescue=10,
                                         if_special_event_duel=False),
                         SimpleNamespace(duel_success_flag=True, duel_loc=None))
        scene = 'activity'
        own_boss = raid
        if raid:
            bot.rotation_phase = 'owned_batch'
            bot._batch_boss_active = True
        actions = []

        def observe(**kwargs):
            if scene == 'banner':
                return banner  # No number of polls advances this page.
            if scene in ('participants', 'final_next', 'points'):
                return entry.Observation(results=True, result_action=entry.Point(460, 980),
                                         result_kind='confirm' if scene == 'points' else 'next')
            return fixtures.PAGE if own_boss else fixtures.NO_BOSS

        def click(*point, **kwargs):
            nonlocal scene
            self.assertEqual(bot.completed_duels, 0)
            self.assertEqual(bot.completed_summons, 0)
            self.assertEqual(bot.rotation_phase, 'owned_batch' if raid else 'startup_owned')
            expected = banner.result_action if scene == 'banner' else entry.Point(460, 980)
            self.assertEqual(point, expected)
            actions.append(scene)
            scene = {'banner': 'participants', 'participants': 'final_next',
                     'final_next': 'points' if include_points else 'activity', 'points': 'activity'}[scene]

        def battle():
            nonlocal scene, own_boss
            scene = 'banner'
            own_boss = False

        with mock.patch.object(entry, '_observe', side_effect=observe), \
                mock.patch.object(entry, 'task_sleep'), \
                mock.patch.object(entry.ClickUtils.pyautogui, 'click', side_effect=click), \
                mock.patch.object(bot, '_wait_for_entry_overlay', return_value=False), \
                mock.patch('duel_module.RescueDuel.ClickUtils.get_img_location', return_value=None), \
                mock.patch('duel_module.RescueDuel.observe_rescue_page', side_effect=observe), \
                mock.patch('duel_module.RescueDuel.summon_own_boss') as summon, \
                mock.patch('duel_module.RescueDuel.wait_for_rescue_entry'), \
                mock.patch('duel_module.RescueDuel.select_rescue_entry', return_value=True), \
                mock.patch.object(bot, 'before_duel'), \
                mock.patch.object(bot, 'in_duel', side_effect=battle), \
                mock.patch.object(bot, '_dismiss_appearance_popup'), \
                mock.patch('duel_module.BaseDuel.task_sleep'), \
                mock.patch('duel_module.BaseDuel.DuelUtils.if_exist_reward', return_value=False), \
                mock.patch('duel_module.BaseDuel.DuelUtils.if_exist_end_reward', return_value=True):
            bot.work()
        self.assertEqual(actions, ['banner', 'participants', 'final_next'] + (['points'] if include_points else []))
        self.assertEqual(scene, 'activity')
        self.assertEqual(bot.completed_duels, 1)
        self.assertEqual(bot.rotation_phase, 'owned_batch')
        self.assertEqual(bot.completed_summons, 1 if raid else 0)
        summon.assert_not_called()

    def test_banner_requires_click_before_participants_and_final_next_count_as_settled(self):
        self.run_flow()

    def test_blue_owned_raid_requires_click_before_final_next(self):
        self.run_flow(raid=True)

    def test_blue_owned_raid_can_drain_optional_points_good_after_chests(self):
        self.run_flow(raid=True, include_points=True)


if __name__ == '__main__':
    unittest.main()
