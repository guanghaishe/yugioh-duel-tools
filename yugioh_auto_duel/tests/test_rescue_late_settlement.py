import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest import mock
from PIL import Image
from tests import test_rescue_duel as fixtures
from duel_module.RescueDuel import RescueDuel
from util import RescueDuelEntry as entry
from util.TaskControl import TaskControl, TaskCancelled, task_scope


def result(kind, point=(460, 980)):
    return entry.Observation(results=True, result_action=entry.Point(*point), result_kind=kind)


class NativeClearActivityTest(unittest.TestCase):
    def test_latest_native_participants_matches_result_in_all_entry_modes(self):
        with Image.open(fixtures.PROJECT_ROOT / 'tests/fixtures/rescue_participants_after_rescue_native.png') as frame, \
                mock.patch.object(entry, '_locate', side_effect=fixtures.RescuePageDetectionTest.locate_template):
            self.assertEqual(frame.size, (1383, 1089))
            for flags in ({}, {'rescuing': True}, {'summoning': True}):
                observation = entry.detect_entry(frame, **flags)
                self.assertTrue(observation.results)
                self.assertEqual(observation.result_kind, 'participants')
                self.assertIsNone(observation.summon)

    def test_modal_without_animated_title_or_next_still_cannot_prove_clear_activity(self):
        for filename in ('rescue_participants_after_rescue_native.png', 'rescue_participants_late_native.png'):
            with self.subTest(filename=filename), \
                    Image.open(fixtures.PROJECT_ROOT / 'tests/fixtures' / filename).convert('RGB') as frame, \
                    mock.patch.object(entry, '_locate', side_effect=fixtures.RescuePageDetectionTest.locate_template):
                frame.paste((0, 0, 0), (0, 0, 850, 125))
                frame.paste((0, 0, 0), (200, 1000, 730, 1089))
                observation = entry.detect_entry(frame, rescuing=True)
                self.assertTrue(observation.owner)
                self.assertFalse(observation.results)
                self.assertFalse(observation.activity_clear)

    def test_clear_native_activity_accepts_section_and_legacy_owner(self):
        for filename in ('rescue_visible_section_native.png', 'rescue_rotation_physical.png'):
            with self.subTest(filename=filename), \
                    Image.open(fixtures.PROJECT_ROOT / 'tests/fixtures' / filename).convert('RGB') as frame, \
                    mock.patch.object(entry, '_locate', side_effect=fixtures.RescuePageDetectionTest.locate_template):
                observation = entry.detect_entry(frame, rescuing=True)
                self.assertTrue(observation.activity_clear)
                self.assertIsNotNone(observation.upper)
                if filename == 'rescue_rotation_physical.png':
                    with mock.patch.object(entry, '_visible_rescue_section', return_value=None):
                        self.assertTrue(entry.detect_entry(frame, rescuing=True).activity_clear)


class LateSummonRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.bot = RescueDuel(None, SimpleNamespace(duel_success_flag=True, duel_loc=None))
        self.observe = self.enterContext(mock.patch.object(entry, '_observe'))
        self.click = self.enterContext(mock.patch.object(entry.ClickUtils.pyautogui, 'click'))
        self.enterContext(mock.patch.object(entry, 'task_sleep'))

    def test_known_results_after_each_summon_stage_preserve_resource_history(self):
        for interrupted in ('open', 'permit', 'confirm'):
            for kind in ('next', 'confirm'):
                with self.subTest(interrupted=interrupted, kind=kind):
                    self.bot.runtime_context.duel_success_flag = True
                    self.click.reset_mock()
                    scene = 'activity'
                    interrupted_once = False
                    actions = []

                    def observe(**kwargs):
                        return {'activity': fixtures.NO_BOSS, 'permit': fixtures.PERMIT,
                                'appeared': fixtures.APPEARED, 'page': fixtures.PAGE,
                                'result': result(kind)}[scene]

                    def click(*point, **kwargs):
                        nonlocal scene, interrupted_once
                        if scene == 'result':
                            actions.append('result')
                            scene = {'open': 'activity', 'permit': 'appeared', 'confirm': 'page'}[interrupted]
                            return
                        name = {'activity': 'open', 'permit': 'permit', 'appeared': 'confirm'}[scene]
                        actions.append(name)
                        scene = {'open': 'permit', 'permit': 'appeared', 'confirm': 'page'}[name]
                        if name == interrupted and not interrupted_once:
                            scene = 'result'
                            interrupted_once = True

                    self.observe.side_effect = observe
                    self.click.side_effect = click
                    self.assertEqual(entry.summon_own_boss(self.bot), fixtures.PAGE)
                    expected = ['open', 'permit', 'confirm']
                    if interrupted == 'open':
                        expected = ['open', 'result', 'open', 'permit', 'confirm']
                    else:
                        expected.insert(expected.index(interrupted) + 1, 'result')
                    self.assertEqual(actions, expected)
                    self.assertEqual(actions.count('permit'), 1)
                    self.assertEqual(actions.count('confirm'), 1)

    def test_result_can_return_to_existing_permit_dialog_without_reopening(self):
        self.observe.side_effect = ([fixtures.NO_BOSS] * 4 + [result('next')] * 2
                                    + [fixtures.PERMIT] * 3 + [fixtures.APPEARED, fixtures.PAGE])
        self.assertEqual(entry.summon_own_boss(self.bot), fixtures.PAGE)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon, (460, 980), fixtures.PERMIT.permit_use,
                          fixtures.APPEARED.appeared])

    def test_recovery_after_spending_never_reopens_or_reuses_permit(self):
        polls = iter([fixtures.NO_BOSS] * 4 + [fixtures.PERMIT, result('next'), result('next')])
        self.observe.side_effect = lambda **kwargs: next(polls, fixtures.NO_BOSS)
        with self.assertRaises(entry.RescueEntryError):
            entry.summon_own_boss(self.bot)
        self.assertFalse(self.bot.runtime_context.duel_success_flag)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon, fixtures.PERMIT.permit_use, (460, 980)])

    def test_capture_or_result_input_failure_stops_without_repeating_spend(self):
        for failure in ('capture', 'input'):
            with self.subTest(failure=failure):
                self.click.reset_mock()
                self.bot.runtime_context.duel_success_flag = True
                observations = iter([fixtures.NO_BOSS] * 4 + [fixtures.PERMIT, result('next')])

                def observe(**kwargs):
                    try:
                        return next(observations)
                    except StopIteration:
                        if failure == 'capture':
                            raise OSError('capture failed')
                        return result('next')

                def click(*point, **kwargs):
                    if point == (460, 980):
                        raise OSError('input failed')

                self.observe.side_effect = observe
                self.click.side_effect = click
                with self.assertRaises(entry.RescueEntryError):
                    entry.summon_own_boss(self.bot)
                self.assertFalse(self.bot.runtime_context.duel_success_flag)
                actions = [call.args for call in self.click.call_args_list]
                self.assertEqual(actions.count(fixtures.NO_BOSS.summon), 1)
                self.assertEqual(actions.count(fixtures.PERMIT.permit_use), 1)

    def test_dimmed_background_never_authorizes_summon_or_scroll(self):
        self.observe.return_value = replace(fixtures.NO_BOSS, activity_clear=False)
        with mock.patch.object(entry.ClickUtils.pyautogui, 'scroll') as scroll:
            with self.assertRaises(entry.RescueEntryError):
                entry.summon_own_boss(self.bot)
        self.click.assert_not_called()
        scroll.assert_not_called()

    def test_persistent_result_and_header_are_bounded_after_open(self):
        for overlay in (result('next'), entry.Observation(results=True, result_kind='participants')):
            with self.subTest(overlay=overlay):
                self.click.reset_mock()
                self.bot.runtime_context.duel_success_flag = True
                polls = iter([fixtures.NO_BOSS] * 4)
                self.observe.side_effect = lambda **kwargs: next(polls, overlay)
                with self.assertRaises(entry.RescueEntryError):
                    entry.summon_own_boss(self.bot)
                self.assertLessEqual(self.click.call_count, 11)
                self.assertNotIn(fixtures.PERMIT.permit_use,
                                 [call.args for call in self.click.call_args_list])

    def test_pause_relocates_result_and_stop_prevents_resource_input(self):
        for stop in (False, True):
            with self.subTest(stop=stop):
                control = TaskControl()
                polls = 0
                result_clicked = False
                self.click.reset_mock()
                moved = result('next', (560, 980))

                def click(*point, **kwargs):
                    nonlocal result_clicked
                    if point == moved.result_action:
                        result_clicked = True

                self.click.side_effect = click

                def observe(**kwargs):
                    nonlocal polls
                    polls += 1
                    if polls == 5:
                        control.stop() if stop else control.pause()
                        if not stop:
                            control.resume()
                        return result('next')
                    if polls >= 6 and not result_clicked:
                        return moved
                    return fixtures.NO_BOSS if polls <= 4 else fixtures.PAGE

                self.observe.side_effect = observe
                with task_scope(control):
                    if stop:
                        with self.assertRaises(TaskCancelled):
                            entry.summon_own_boss(self.bot)
                    else:
                        self.assertEqual(entry.summon_own_boss(self.bot), fixtures.PAGE)
                actions = [call.args for call in self.click.call_args_list]
                self.assertEqual(actions, [fixtures.NO_BOSS.summon] if stop else
                                 [fixtures.NO_BOSS.summon, moved.result_action])


class DirectSummonProgressTest(unittest.TestCase):
    setUp = LateSummonRecoveryTest.setUp

    def native_appeared(self):
        path = fixtures.PROJECT_ROOT / 'tests/fixtures/rescue_direct_summon_appeared_native.png'
        with Image.open(path).convert('RGB') as frame, \
                mock.patch.object(entry, '_locate', side_effect=fixtures.RescuePageDetectionTest.locate_template):
            self.assertEqual(frame.size, (1944, 1144))
            observation = entry.detect_entry(frame, origin=(439, 325), summoning=True)
        self.assertIsNotNone(observation.appeared)
        self.assertLessEqual(abs(observation.appeared.x - 1400), 1)
        self.assertLessEqual(abs(observation.appeared.y - 1031), 1)
        self.assertFalse(observation.support_items)
        self.assertFalse(observation.results)
        return observation

    def test_native_free_summon_direct_open_to_appeared_confirms_without_permit_input(self):
        appeared = self.native_appeared()
        scene = 'activity'

        def observe(**kwargs):
            return {'activity': fixtures.NO_BOSS, 'appeared': appeared, 'page': fixtures.PAGE}[scene]

        def click(*point, **kwargs):
            nonlocal scene
            if scene == 'activity':
                self.assertEqual(point, fixtures.NO_BOSS.summon)
                scene = 'appeared'
            elif scene == 'appeared':
                self.assertEqual(point, appeared.appeared)
                scene = 'page'
            else:
                self.fail('must not replay an input after appearance')

        self.observe.side_effect = observe
        self.click.side_effect = click
        self.assertEqual(entry.summon_own_boss(self.bot), fixtures.PAGE)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon, appeared.appeared])
        self.assertTrue(self.bot.runtime_context.duel_success_flag)

    def test_late_next_before_or_after_free_summon_confirmation_keeps_progress(self):
        for interrupt in ('before_confirmation', 'after_confirmation'):
            with self.subTest(interrupt=interrupt):
                self.bot.runtime_context.duel_success_flag = True
                self.click.reset_mock()
                scene = 'activity'
                actions = []

                def observe(**kwargs):
                    return {'activity': fixtures.NO_BOSS, 'appeared': fixtures.APPEARED,
                            'next': result('next'), 'page': fixtures.PAGE}[scene]

                def click(*point, **kwargs):
                    nonlocal scene
                    if scene == 'activity':
                        self.assertEqual(point, fixtures.NO_BOSS.summon)
                        actions.append('open')
                        scene = 'next' if interrupt == 'before_confirmation' else 'appeared'
                    elif scene == 'next':
                        self.assertEqual(point, (460, 980))
                        actions.append('next')
                        scene = 'appeared' if interrupt == 'before_confirmation' else 'page'
                    elif scene == 'appeared':
                        self.assertEqual(point, fixtures.APPEARED.appeared)
                        actions.append('confirm')
                        scene = 'page' if interrupt == 'before_confirmation' else 'next'
                    else:
                        self.fail(f'unexpected resource input in {scene}')

                self.observe.side_effect = observe
                self.click.side_effect = click
                self.assertEqual(entry.summon_own_boss(self.bot), fixtures.PAGE)
                self.assertEqual(actions, ['open', 'next', 'confirm'] if interrupt == 'before_confirmation'
                                 else ['open', 'confirm', 'next'])

    def test_free_summon_confirmation_is_never_repeated_on_persistent_appeared(self):
        observations = iter([fixtures.NO_BOSS] * 4)
        self.observe.side_effect = lambda **kwargs: next(observations, fixtures.APPEARED)
        with self.assertRaises(entry.RescueEntryError):
            entry.summon_own_boss(self.bot)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon, fixtures.APPEARED.appeared])
        self.assertFalse(self.bot.runtime_context.duel_success_flag)

    def test_appeared_without_submitted_open_does_not_authorize_confirmation(self):
        self.observe.return_value = fixtures.APPEARED
        with self.assertRaises(entry.RescueEntryError):
            entry._summon_own_boss()
        self.click.assert_not_called()

    def test_late_permit_after_free_confirmation_is_not_used(self):
        self.observe.side_effect = ([fixtures.NO_BOSS] * 4 + [fixtures.APPEARED]
                                    + [fixtures.PERMIT] * 3 + [fixtures.PAGE])
        self.assertEqual(entry.summon_own_boss(self.bot), fixtures.PAGE)
        self.assertEqual([call.args for call in self.click.call_args_list],
                         [fixtures.NO_BOSS.summon, fixtures.APPEARED.appeared])

    def test_pause_relocates_free_confirmation_or_stop_prevents_it(self):
        for stop in (False, True):
            with self.subTest(stop=stop):
                control = TaskControl()
                self.click.reset_mock()
                polls = 0
                confirmed = False
                moved = entry.Point(520, 540)

                def observe(**kwargs):
                    nonlocal polls
                    polls += 1
                    if polls <= 4:
                        return fixtures.NO_BOSS
                    if polls == 5:
                        control.stop() if stop else control.pause()
                        if not stop:
                            control.resume()
                        return fixtures.APPEARED
                    return fixtures.PAGE if confirmed else entry.Observation(appeared=moved)

                def click(*point, **kwargs):
                    nonlocal confirmed
                    if point != fixtures.NO_BOSS.summon:
                        self.assertEqual(point, moved)
                        confirmed = True

                self.observe.side_effect = observe
                self.click.side_effect = click
                with task_scope(control):
                    if stop:
                        with self.assertRaises(TaskCancelled):
                            entry.summon_own_boss(self.bot)
                    else:
                        self.assertEqual(entry.summon_own_boss(self.bot), fixtures.PAGE)
                self.assertEqual([call.args for call in self.click.call_args_list],
                                 [fixtures.NO_BOSS.summon] if stop else [fixtures.NO_BOSS.summon, moved])


class LateSettlementIntegrationTest(unittest.TestCase):
    def run_settlement(self, include_points, owned_survives=False):
        context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        bot = RescueDuel(SimpleNamespace(rescue_duel_summons_per_rescue=10,
                                         if_special_event_duel=False), context)
        scene = 'activity'
        if owned_survives:
            bot.rotation_phase = 'owned_batch'
            bot._batch_boss_active = True
        activity = fixtures.PAGE if owned_survives else fixtures.NO_BOSS
        clean_polls = 0
        actions = []

        def observe(**kwargs):
            nonlocal scene, clean_polls
            if scene == 'transition':
                clean_polls += 1
                if clean_polls > 12:
                    scene = 'participants'
                else:
                    return replace(activity, activity_clear=False)
            if scene in ('participants', 'chests', 'points'):
                return result({'participants': 'participants', 'chests': 'next',
                               'points': 'confirm'}[scene])
            return replace(activity, activity_clear=True)

        def click(*point, **kwargs):
            nonlocal scene
            self.assertEqual(bot.completed_duels, 0)
            self.assertEqual(bot.rotation_phase, 'owned_batch' if owned_survives else 'startup_owned')
            self.assertEqual(point, (460, 980))
            actions.append(scene)
            scene = {'participants': 'chests', 'chests': 'points' if include_points else 'settled',
                     'points': 'settled'}[scene]

        def battle():
            nonlocal scene
            scene = 'transition'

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
                mock.patch('duel_module.BaseDuel.DuelUtils.get_hao_loc', return_value=None), \
                mock.patch('duel_module.BaseDuel.DuelUtils.if_exist_reward', return_value=False), \
                mock.patch('duel_module.BaseDuel.DuelUtils.if_exist_end_reward', return_value=True):
            bot.work()
        self.assertEqual(actions, ['participants', 'chests'] + (['points'] if include_points else []))
        self.assertEqual(scene, 'settled')
        self.assertEqual(bot.completed_duels, 1)
        self.assertEqual(bot.rotation_phase, 'owned_batch')
        self.assertEqual(bot.completed_summons, 0)
        summon.assert_not_called()

    def test_transient_dimmed_background_does_not_finish_before_optional_points(self):
        self.run_settlement(include_points=True)

    def test_last_next_returns_directly_to_activity_without_requiring_good(self):
        self.run_settlement(include_points=False)

    def test_surviving_own_boss_next_only_settlement_counts_battle_without_completed_summon(self):
        self.run_settlement(include_points=False, owned_survives=True)

    def test_x_ten_continues_after_full_rescue_settlement_and_intercepted_summon(self):
        bot = RescueDuel(SimpleNamespace(rescue_duel_summons_per_rescue=10,
                                         if_special_event_duel=False),
                         SimpleNamespace(duel_success_flag=True, duel_loc=None))
        scene = 'activity'
        own_boss = False
        dim_polls = 0
        interrupted_open = False
        battle_number = 0
        actions = []

        def observe(**kwargs):
            nonlocal scene, dim_polls
            activity = fixtures.PAGE if own_boss else fixtures.NO_BOSS
            if scene == 'transition':
                dim_polls += 1
                if dim_polls <= 12:
                    return replace(activity, activity_clear=False)
                scene = 'completed_banner' if bot.rotation_phase != 'owned_batch' else 'completed_raid_banner'
            if scene == 'completed_banner':
                return result('completed_rescue', (381, 485))
            if scene == 'completed_raid_banner':
                return result('completed_raid', (981, 518))
            if scene in ('participants', 'chests', 'intercepted_open'):
                return result('next')
            return {'activity': activity, 'permit': fixtures.PERMIT,
                    'appeared': fixtures.APPEARED}[scene]

        def click(*point, **kwargs):
            nonlocal scene, own_boss, interrupted_open
            self.assertEqual(bot.completed_duels, battle_number)
            if scene == 'completed_banner':
                self.assertEqual(point, (381, 485))
                actions.append('completed_banner')
                scene = 'participants'
            elif scene == 'completed_raid_banner':
                self.assertEqual(point, (981, 518))
                actions.append('completed_raid_banner')
                scene = 'participants'
            elif scene in ('participants', 'chests'):
                self.assertEqual(point, (460, 980))
                actions.append(scene)
                scene = 'chests' if scene == 'participants' else 'activity'
            elif scene == 'activity':
                self.assertEqual(point, fixtures.NO_BOSS.summon)
                actions.append('open')
                scene = 'permit' if interrupted_open else 'intercepted_open'
                interrupted_open = True
            elif scene == 'intercepted_open':
                self.assertEqual(point, (460, 980))
                actions.append('late_next')
                scene = 'activity'
            elif scene == 'permit':
                self.assertEqual(point, fixtures.PERMIT.permit_use)
                actions.append('permit')
                scene = 'appeared'
            elif scene == 'appeared':
                self.assertEqual(point, fixtures.APPEARED.appeared)
                actions.append('appeared')
                own_boss = True
                scene = 'activity'
            else:
                self.fail(f'unexpected input in {scene}')

        def start_battle():
            nonlocal scene, own_boss, dim_polls
            scene = 'transition'
            own_boss = False
            dim_polls = 0

        with mock.patch.object(entry, '_observe', side_effect=observe), \
                mock.patch.object(entry, 'task_sleep'), \
                mock.patch.object(entry.ClickUtils.pyautogui, 'click', side_effect=click), \
                mock.patch.object(bot, '_wait_for_entry_overlay', return_value=False), \
                mock.patch('duel_module.RescueDuel.ClickUtils.get_img_location', return_value=None), \
                mock.patch('duel_module.RescueDuel.observe_rescue_page', side_effect=observe), \
                mock.patch('duel_module.RescueDuel.wait_for_rescue_entry') as rescue, \
                mock.patch('duel_module.RescueDuel.select_rescue_entry', return_value=True), \
                mock.patch.object(bot, 'before_duel'), \
                mock.patch.object(bot, 'in_duel', side_effect=start_battle), \
                mock.patch.object(bot, '_dismiss_appearance_popup'), \
                mock.patch('duel_module.BaseDuel.task_sleep'), \
                mock.patch('duel_module.BaseDuel.DuelUtils.if_exist_reward', return_value=False), \
                mock.patch('duel_module.BaseDuel.DuelUtils.if_exist_end_reward', return_value=True):
            for battle_number in range(12):
                bot.work()
                self.assertEqual(scene, 'activity')
                self.assertEqual(bot.completed_duels, battle_number + 1)
        self.assertEqual(rescue.call_count, 2)
        self.assertEqual(actions.count('completed_banner'), 2)
        self.assertEqual(actions.count('completed_raid_banner'), 10)
        self.assertEqual(actions.count('participants'), 12)
        self.assertEqual(actions.count('chests'), 12)
        self.assertEqual(actions.count('open'), 11)
        self.assertEqual(actions.count('late_next'), 1)
        self.assertEqual(actions.count('permit'), 10)
        self.assertEqual(actions.count('appeared'), 10)
        self.assertEqual(bot.rotation_phase, 'owned_batch')
        self.assertEqual(bot.completed_summons, 0)


if __name__ == '__main__':
    unittest.main()
