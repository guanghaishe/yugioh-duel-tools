"""Interrupted dialogue must recover before map phases or another GUI task."""

import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from constant import CommonConstants
from duel_module.BaseDuel import BaseDuel, MapPageError
from gui.YugiohGUI import YugiohGUI
from util.MapPageDetector import MapPageObservation, ScreenPoint


class DialogueRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True, duel_loc=None)
        self.bot = BaseDuel(SimpleNamespace(if_special_event_duel=False), self.context)
        self.arrow = ScreenPoint(830, 1090)
        self.ready = ScreenPoint(600, 900)
        self.toggle = ScreenPoint(900, 980)
        self.dialogue = MapPageObservation(overlay="dialogue", overlay_action=self.arrow)
        self.prompt = MapPageObservation(overlay="duel_prompt", overlay_action=self.ready)
        mock.patch.object(BaseDuel, "_dismiss_appearance_popup").start()
        mock.patch("duel_module.BaseDuel.task_sleep").start()
        self.retry = mock.patch("duel_module.BaseDuel.CommonUtils.click_retry").start()
        self.observe = mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page").start()
        self.click = mock.patch("duel_module.BaseDuel.ClickUtils.click_by_location", return_value=True).start()
        self.click_image = mock.patch("duel_module.BaseDuel.ClickUtils.click_by_img", return_value=True).start()
        self.locate = mock.patch("duel_module.BaseDuel.ClickUtils.get_img_location", return_value=None).start()
        self.duel_logo = mock.patch("duel_module.BaseDuel.DuelUtils.get_duel_logo_loc", return_value=None).start()
        self.all_logos = mock.patch("duel_module.BaseDuel.DuelUtils.get_all_duel_logo_locs",
                                    return_value=[self.ready]).start()
        self.addCleanup(mock.patch.stopall)

    def test_successful_dialogue_resets_missing_streak(self):
        dialogue_reads = iter([None] * 5 + [self.arrow] + [None] * 5 + [self.arrow])
        self.locate.side_effect = lambda image, **_: (
            next(dialogue_reads) if image == CommonConstants.dialog_mark_img and not self.click.called else None
        )
        self.duel_logo.side_effect = lambda: (
            self.ready if self.click_image.call_count >= 2 and not self.click.called else None
        )
        self.bot.before_duel()
        self.assertTrue(self.context.duel_success_flag)
        self.assertEqual(self.click_image.call_count, 2)
        self.click.assert_called_once_with(self.ready)

    def test_retry_is_processed_before_missing_dialogue_check(self):
        scene = {"network": True}
        self.retry.side_effect = lambda: scene.update(network=False)

        def locate(image, **_):
            self.assertFalse(scene["network"])
            return self.arrow if image == CommonConstants.dialog_mark_img and not self.click.called else None

        self.locate.side_effect = locate
        self.duel_logo.side_effect = lambda: self.ready if not self.click.called else None
        self.bot.before_duel()
        self.assertTrue(self.context.duel_success_flag)
        self.click.assert_called_once_with(self.ready)

    def test_ready_option_does_not_require_another_dialogue(self):
        self.duel_logo.side_effect = [self.ready, None]
        self.bot.before_duel()
        self.click_image.assert_not_called()
        self.click.assert_called_once_with(self.ready)
        self.assertTrue(self.context.duel_success_flag)

    def test_network_retry_during_duel_entry_can_return_to_dialogue(self):
        self.context.duel_loc = self.ready
        scene = {"state": "prompt", "entries": 0}

        def click(point):
            scene["entries"] += 1
            scene["state"] = "dialogue" if scene["entries"] == 1 else "battle"
            return True

        self.click.side_effect = click
        self.locate.side_effect = lambda image, **_: (
            self.arrow if image == CommonConstants.dialog_mark_img and scene["state"] == "dialogue" else None
        )
        self.click_image.side_effect = lambda _: scene.update(state="prompt") or True
        self.duel_logo.side_effect = lambda: self.ready if scene["state"] == "prompt" else None
        self.bot.before_duel()
        self.assertEqual(scene["entries"], 2)
        self.assertEqual(scene["state"], "battle")
        self.assertTrue(self.context.duel_success_flag)

    def test_failed_duel_entry_click_is_not_accepted_as_entering_battle(self):
        self.context.duel_loc = self.ready
        self.click.return_value = False
        self.bot.before_duel()
        self.assertFalse(self.context.duel_success_flag)

    def test_failed_dialogue_click_returns_to_caller_for_recovery(self):
        self.locate.side_effect = lambda image, **_: self.arrow if image == CommonConstants.dialog_mark_img else None
        self.click_image.return_value = False
        self.bot.before_duel()
        self.assertFalse(self.context.duel_success_flag)
        self.click.assert_not_called()

    def test_repeated_entry_returns_to_dialogue_are_bounded(self):
        self.context.duel_loc = self.ready
        scene = {"state": "prompt"}
        self.click.side_effect = lambda _: scene.update(state="dialogue") or True
        self.locate.side_effect = lambda image, **_: (
            self.arrow if image == CommonConstants.dialog_mark_img and scene["state"] == "dialogue" else None
        )
        self.click_image.side_effect = lambda _: scene.update(state="prompt") or True
        self.duel_logo.side_effect = lambda: self.ready if scene["state"] == "prompt" else None
        self.bot.before_duel()
        self.assertEqual(self.click.call_count, 3)
        self.assertFalse(self.context.duel_success_flag)

    def test_normal_dialogue_without_duel_options_is_also_bounded(self):
        self.bot.DIALOGUE_RECOVERY_MAX_ACTIONS = 4
        self.locate.side_effect = lambda image, **_: self.arrow if image == CommonConstants.dialog_mark_img else None
        self.bot.before_duel()
        self.assertEqual(self.click_image.call_count, 4)
        self.click.assert_not_called()
        self.assertFalse(self.context.duel_success_flag)

    def test_failed_before_duel_does_not_run_later_lifecycle_stages(self):
        self.context.duel_loc = self.ready
        with mock.patch.object(self.bot, "before_duel", side_effect=lambda: setattr(
                self.context, "duel_success_flag", False)), \
                mock.patch.object(self.bot, "in_duel") as battle, \
                mock.patch.object(self.bot, "after_duel") as settlement, \
                mock.patch.object(self.bot, "finish") as finish:
            self.bot.duel()
        self.assertIsNone(self.context.duel_loc)
        battle.assert_not_called()
        settlement.assert_not_called()
        finish.assert_not_called()

    def test_visible_duel_end_clicks_without_an_extra_polling_wait(self):
        self.locate.side_effect = lambda image, **_: self.ready if image == CommonConstants.end_duel_img else None
        with mock.patch("duel_module.BaseDuel.task_sleep") as sleep:
            self.bot.in_duel()
        self.click.assert_called_once_with(self.ready)
        self.assertEqual(sum(call.args[0] for call in sleep.call_args_list), 3)
        self.assertEqual(self.retry.call_count, 2)

    def test_duel_end_clicks_compact_evaluation_before_the_transition_wait(self):
        self.locate.side_effect = {
            CommonConstants.end_duel_img: self.ready,
            CommonConstants.duel_evaluation_compact_img: self.arrow,
        }.get
        with mock.patch("duel_module.BaseDuel.task_sleep") as sleep:
            self.bot.in_duel()
        self.assertEqual(self.click.call_args_list, [mock.call(self.ready), mock.call(self.arrow)])
        sleep.assert_not_called()
        self.retry.assert_called_once()

    def test_evaluation_leaves_next_button_for_settlement(self):
        self.locate.side_effect = {
            CommonConstants.duel_evaluation_img: self.arrow,
            CommonConstants.next_step_img: self.ready,
        }.get
        self.assertTrue(self.bot._fast_forward_duel_evaluation())
        self.click.assert_not_called()

    def test_evaluation_does_not_click_through_network_retry(self):
        self.locate.side_effect = {
            CommonConstants.duel_evaluation_img: self.arrow,
            CommonConstants.retry_img: self.ready,
        }.get
        self.assertFalse(self.bot._fast_forward_duel_evaluation())
        self.click.assert_not_called()

    def test_retry_then_long_dialogue_then_duel_resumes_before_home(self):
        retry = ScreenPoint(650, 640)
        self.observe.side_effect = [
            MapPageObservation(overlay="network_retry", overlay_action=retry),
            *([self.dialogue] * 8), self.prompt,
            MapPageObservation(mode="world", toggle=self.toggle),
            MapPageObservation(mode="home"),
        ]
        events = []
        self.click.side_effect = lambda point: events.append(point) or True
        with mock.patch.object(self.bot, "_resume_interrupted_duel",
                               side_effect=lambda _: events.append("complete_duel")) as resume:
            self.bot._ensure_map_page("home")
        self.assertEqual(events, [retry] + [self.arrow] * 8 + ["complete_duel", self.toggle])
        resume.assert_called_once_with(self.ready)
        self.assertTrue(self.context.duel_success_flag)

    def test_last_network_retry_does_not_consume_home_switch_budget(self):
        retry = MapPageObservation(overlay="network_retry", overlay_action=self.ready)
        self.observe.side_effect = [retry] * 3 + [
            MapPageObservation(mode="world", toggle=self.toggle), MapPageObservation(mode="home")
        ]
        self.bot._ensure_map_page("home")
        self.assertEqual(self.click.call_count, 4)

    def test_dialogue_can_end_directly_on_map_without_starting_duel(self):
        self.observe.side_effect = [self.dialogue, MapPageObservation(mode="world")]
        with mock.patch.object(self.bot, "_resume_interrupted_duel") as resume:
            self.bot._ensure_map_page("world")
        resume.assert_not_called()
        self.click.assert_called_once_with(self.arrow)

    def test_dialogue_click_failure_stops_before_map_navigation(self):
        self.observe.return_value = self.dialogue
        self.click.return_value = False
        with self.assertRaisesRegex(MapPageError, "恢复人物对话点击失败"):
            self.bot._ensure_map_page("home")
        self.click.assert_called_once_with(self.arrow)
        self.assertFalse(self.context.duel_success_flag)

    def test_persistent_dialogue_has_its_own_action_bound(self):
        self.observe.return_value = self.dialogue
        self.bot.DIALOGUE_RECOVERY_MAX_ACTIONS = 4
        with self.assertRaisesRegex(MapPageError, "恢复人物对话超时"):
            self.bot._ensure_map_page("home")
        self.assertEqual(self.click.call_count, 4)

    def test_header_without_next_arrow_does_not_click_background(self):
        self.observe.return_value = MapPageObservation(overlay="dialogue")
        with self.assertRaises(MapPageError):
            self.bot._ensure_map_page("home")
        self.click.assert_not_called()

    def test_capture_error_after_dialogue_does_not_count_as_map(self):
        self.observe.side_effect = [self.dialogue, OSError("capture failed")]
        with self.assertRaisesRegex(MapPageError, "识别异常"):
            self.bot._ensure_map_page("world")
        self.assertFalse(self.context.duel_success_flag)

    def test_recovery_completes_existing_duel_without_prepare_or_finish(self):
        self.context.duel_success_flag = False
        events = []
        with mock.patch.object(BaseDuel, "prepare") as prepare, \
                mock.patch.object(BaseDuel, "before_duel", side_effect=lambda: events.append("start")), \
                mock.patch.object(BaseDuel, "in_duel", side_effect=lambda: events.append("battle")), \
                mock.patch.object(BaseDuel, "after_duel", side_effect=lambda: events.append("results")), \
                mock.patch.object(BaseDuel, "finish") as finish:
            self.bot._resume_interrupted_duel(self.ready)
        self.assertEqual(events, ["start", "battle", "results"])
        prepare.assert_not_called()
        finish.assert_not_called()
        self.assertTrue(self.context.duel_success_flag)

    def test_failed_resume_never_runs_battle_or_settlement(self):
        with mock.patch.object(BaseDuel, "before_duel", side_effect=lambda: setattr(
                self.context, "duel_success_flag", False)), \
                mock.patch.object(BaseDuel, "in_duel") as battle, \
                mock.patch.object(BaseDuel, "after_duel") as settlement:
            with self.assertRaisesRegex(MapPageError, "未完成决斗恢复失败"):
                self.bot._resume_interrupted_duel(self.ready)
        battle.assert_not_called()
        settlement.assert_not_called()

    def test_repeated_duel_prompt_is_not_started_indefinitely(self):
        self.observe.return_value = self.prompt
        with mock.patch.object(self.bot, "_resume_interrupted_duel") as resume:
            with self.assertRaisesRegex(MapPageError, "未完成决斗恢复失败"):
                self.bot._ensure_map_page("world")
        resume.assert_called_once_with(self.ready)

    def test_new_gui_task_recovers_dialogue_and_clears_previous_failure(self):
        self.context.duel_success_flag = False
        self.observe.side_effect = [self.dialogue, self.dialogue, self.prompt,
                                    MapPageObservation(mode="world")]
        gui = YugiohGUI.__new__(YugiohGUI)
        gui.config = self.bot.config
        gui.runtime_context = self.context
        gui.stop_event = threading.Event()
        gui.stop_flag = False
        worker = mock.Mock(side_effect=lambda *_: self.assertTrue(self.context.duel_success_flag))
        with mock.patch.object(BaseDuel, "_resume_interrupted_duel") as resume:
            gui._run_worker(worker, "传送门决斗", 1)
        resume.assert_called_once_with(self.ready)
        worker.assert_called_once_with("传送门决斗", 1)
        self.assertFalse(gui.stop_flag)


if __name__ == "__main__":
    unittest.main()
