"""A transient ready frame after matchmaking does not mean entry failed."""

from types import SimpleNamespace
import threading
import unittest
from unittest import mock

from tests import test_rescue_duel as fixtures
from constant import CommonConstants
from duel_module.BaseDuel import BaseDuel
from duel_module.RescueDuel import RescueDuel
from util import RescueDuelEntry as entry
from util.TaskControl import TaskCancelled, TaskControl, task_scope


READY = fixtures.READY
ENDED = entry.Observation(battle_end=entry.Point(475, 1064))


class ReadyTransitionTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=READY.ready)
        self.bot = BaseDuel(SimpleNamespace(duel_type="rescue_duel"), self.context)
        self.scene = "options"
        self.match_polls = 0
        self.loading_polls = 0
        self.continuation = ENDED
        self.observe = self.enterContext(mock.patch.object(entry, "_observe", side_effect=self.observe_scene))
        self.click = self.enterContext(mock.patch("duel_module.BaseDuel.ClickUtils.click_by_location", side_effect=self.click_option))
        self.raw_click = self.enterContext(mock.patch.object(entry.ClickUtils.pyautogui, "click"))
        self.enterContext(mock.patch.object(entry, "task_sleep"))
        self.enterContext(mock.patch("duel_module.BaseDuel.task_sleep", side_effect=self.delay))
        self.enterContext(mock.patch.object(self.bot, "_dismiss_appearance_popup"))
        self.enterContext(mock.patch("duel_module.BaseDuel.CommonUtils.click_retry"))
        self.logos = self.enterContext(mock.patch("duel_module.BaseDuel.DuelUtils.get_all_duel_logo_locs", side_effect=self.option_locations))
        self.enterContext(mock.patch("duel_module.BaseDuel.DuelUtils.get_duel_logo_loc", side_effect=lambda: READY.ready if self.scene == "options" else None))
        self.locate = self.enterContext(mock.patch("duel_module.BaseDuel.ClickUtils.get_img_location", return_value=None))

    def observe_scene(self, **kwargs):
        if self.scene == "matching":
            self.match_polls += 1
            if self.match_polls == 1:
                return entry.Observation(matching=True)
            self.scene = "returned_ready"
        if self.scene in ("options", "returned_ready"):
            return READY
        if self.scene == "loading":
            self.loading_polls += 1
            if self.loading_polls > 100:
                self.scene = "continued"
                return self.continuation
        if self.scene == "continued":
            return self.continuation
        return entry.Observation()

    def delay(self, seconds):
        # Matchmaking briefly exposes preparation. By the time the caller scans
        # the options again, the game has already continued into the battle.
        if self.scene == "returned_ready" and seconds == 2:
            self.scene = "loading"

    def option_locations(self):
        if self.scene == "options":
            return [READY.ready]
        if self.scene == "continued" and self.continuation.ready is not None:
            return [self.continuation.ready]
        return []

    def click_option(self, point):
        if self.scene == "options":
            self.assertEqual(point, READY.ready)
            self.scene = "matching"
        else:
            self.assertEqual(self.scene, "continued", "unknown frames must never be clicked")
            self.assertEqual(point, self.continuation.ready)
            self.scene = "battle"
        return True

    def test_final_click_matching_transient_ready_then_long_loading_reaches_positive_end(self):
        self.bot.before_duel()
        self.assertTrue(self.context.duel_success_flag)
        self.assertEqual(self.scene, "continued")
        self.assertGreater(self.loading_polls, 100)
        self.click.assert_called_once_with(READY.ready)
        self.raw_click.assert_not_called()

    def test_ready_after_long_loading_uses_fresh_option_without_replaying_old_click(self):
        moved = entry.Point(550, 970)
        self.continuation = entry.Observation(ready=moved)
        self.bot.before_duel()
        self.assertTrue(self.context.duel_success_flag)
        self.assertEqual([call.args[0] for call in self.click.call_args_list], [READY.ready, moved])
        self.assertEqual(self.scene, "battle")
        self.raw_click.assert_not_called()

    def test_matching_inside_prompt_wait_retains_request_after_ready_disappears(self):
        self.context.duel_loc = None
        calls = 0
        original = self.bot._wait_for_entry_overlay

        def wait_overlay():
            nonlocal calls
            calls += 1
            if calls == 2:
                self.scene = "matching"
            return original()

        with mock.patch.object(self.bot, "_wait_for_entry_overlay", side_effect=wait_overlay):
            self.bot.before_duel()
        self.assertTrue(self.context.duel_success_flag)
        self.assertEqual(self.scene, "continued")
        self.assertGreater(self.loading_polls, 100)
        self.click.assert_not_called()

    def test_unconfirmed_rescue_or_unrelated_empty_options_keep_failure_bounded(self):
        for duel_type in ("rescue_duel", "portal_duel"):
            with self.subTest(duel_type=duel_type):
                self.scene = "loading"
                self.context.duel_loc = READY.ready
                self.context.duel_success_flag = True
                self.bot.config.duel_type = duel_type
                self.observe.reset_mock()
                self.bot.before_duel()
                self.assertFalse(self.context.duel_success_flag)
                self.assertLess(self.observe.call_count, 10)
        self.click.assert_not_called()
        self.raw_click.assert_not_called()

    def test_in_duel_repreparation_keeps_same_request_until_positive_end(self):
        self.scene = "matching"
        self.context.duel_loc = None
        self.click.side_effect = lambda point: self.assertEqual(point, ENDED.battle_end) or True
        self.locate.side_effect = lambda path, **kwargs: (
            ENDED.battle_end if path == CommonConstants.end_duel_img and self.scene == "continued" else None
        )
        self.bot.in_duel()
        self.assertTrue(self.context.duel_success_flag)
        self.assertEqual(self.scene, "continued")
        self.assertGreater(self.loading_polls, 100)
        self.click.assert_called_once_with(ENDED.battle_end)
        self.raw_click.assert_not_called()

    def test_worker_counts_once_only_after_end_click_and_settlement(self):
        bot = RescueDuel(SimpleNamespace(duel_type="rescue_duel", rescue_duel_summons_per_rescue=7), self.context)
        end_clicks = []
        original_click = self.click_option

        def click(point):
            self.assertEqual(bot.completed_duels, 0)
            if point == ENDED.battle_end:
                end_clicks.append(point)
                return True
            return original_click(point)

        def settled():
            self.assertEqual(bot.completed_duels, 0)
            self.assertEqual(end_clicks, [ENDED.battle_end])

        self.click.side_effect = click
        self.locate.side_effect = lambda path, **kwargs: (
            ENDED.battle_end if path == CommonConstants.end_duel_img and self.scene == "continued" else None
        )
        with mock.patch.object(bot, "_dismiss_appearance_popup"), \
                mock.patch("duel_module.RescueDuel.observe_rescue_activity", return_value=fixtures.NO_BOSS), \
                mock.patch.object(bot, "after_duel", side_effect=settled) as settlement:
            bot.work()
        settlement.assert_called_once()
        self.assertTrue(self.context.duel_success_flag)
        self.assertEqual(bot.completed_duels, 1)
        self.assertEqual(bot.rotation_phase, "owned_batch")
        self.assertEqual([call.args[0] for call in self.click.call_args_list], [READY.ready, ENDED.battle_end])
        self.raw_click.assert_not_called()

    def test_fresh_before_duel_does_not_inherit_previous_request(self):
        self.bot.before_duel()
        self.assertTrue(self.context.duel_success_flag)
        self.scene = "loading"
        self.context.duel_loc = READY.ready
        self.observe.reset_mock()
        self.bot.before_duel()
        self.assertFalse(self.context.duel_success_flag)
        self.assertLess(self.observe.call_count, 10)
        self.click.assert_called_once()

    def test_capture_failure_during_recovery_stops_without_another_input(self):
        original = self.observe_scene

        def observe(**kwargs):
            if self.scene == "loading":
                raise OSError("capture failed")
            return original(**kwargs)

        self.observe.side_effect = observe
        with self.assertRaises(entry.RescueEntryError):
            self.bot.before_duel()
        self.assertFalse(self.context.duel_success_flag)
        self.click.assert_called_once_with(READY.ready)
        self.raw_click.assert_not_called()

    def test_pause_resume_or_paused_stop_during_recovery_never_replays_input(self):
        for stop in (False, True):
            with self.subTest(stop=stop):
                self.scene = "options"
                self.match_polls = self.loading_polls = 0
                self.context.duel_loc = READY.ready
                self.context.duel_success_flag = True
                self.click.reset_mock()
                control = TaskControl()
                paused = threading.Event()
                errors = []
                original = self.observe_scene
                did_pause = False

                def observe(**kwargs):
                    nonlocal did_pause
                    if self.scene == "loading" and not did_pause:
                        did_pause = True
                        control.pause()
                        paused.set()
                        return entry.Observation()
                    return original(**kwargs)

                def run():
                    try:
                        with task_scope(control):
                            self.bot.before_duel()
                    except BaseException as exc:
                        errors.append(exc)

                self.observe.side_effect = observe
                worker = threading.Thread(target=run)
                worker.start()
                self.assertTrue(paused.wait(2))
                self.click.assert_called_once_with(READY.ready)
                if stop:
                    control.stop()
                else:
                    control.resume()
                worker.join(2)
                self.assertFalse(worker.is_alive())
                if stop:
                    self.assertEqual(len(errors), 1)
                    self.assertIsInstance(errors[0], TaskCancelled)
                else:
                    self.assertEqual(errors, [])
                    self.assertTrue(self.context.duel_success_flag)
                    self.assertEqual(self.scene, "continued")
                self.click.assert_called_once_with(READY.ready)
                self.raw_click.assert_not_called()


if __name__ == "__main__":
    unittest.main()
