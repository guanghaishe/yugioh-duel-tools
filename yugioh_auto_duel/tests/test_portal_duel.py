import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from constant import CommonConstants, PortalConstants  # noqa: E402
from config.Config import Config  # noqa: E402
from duel_module.PortalDuel import PortalDuel  # noqa: E402
from gui.YugiohGUI import YugiohGUI  # noqa: E402
from util.TaskControl import TaskCancelled  # noqa: E402


class PortalDuelTest(unittest.TestCase):
    def setUp(self):
        self.config = SimpleNamespace(
            if_special_event_duel=False,
            portal_duel_return_world_idx=1,
            portal_duel_return_to_world=True,
        )
        self.runtime_context = SimpleNamespace(
            special_event_file_name=None,
            duel_success_flag=True,
        )
        self.duel = PortalDuel(self.config, self.runtime_context)
        mock.patch.object(self.duel, "_portal_button_region", return_value=(100, 700, 1000, 300)).start()
        mock.patch("duel_module.PortalDuel.task_sleep").start()
        mock.patch("duel_module.BaseDuel.task_sleep").start()
        mock.patch("duel_module.PortalDuel.CommonUtils.click_retry").start()
        mock.patch("duel_module.PortalDuel.EventUtils.if_exist_activity", return_value=False).start()
        self.addCleanup(mock.patch.stopall)

    @mock.patch("duel_module.PortalDuel.ClickUtils.click_by_img")
    @mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location")
    def test_prepare_returns_after_insufficient_items(self, get_img_location, click_by_img):
        get_img_location.side_effect = lambda image, **kwargs: (
            object() if image == PortalConstants.insufficient_items_img else None
        )

        self.duel.prepare()

        self.assertTrue(self.duel.insufficient_items)
        self.assertFalse(self.runtime_context.duel_success_flag)
        click_by_img.assert_not_called()

    @mock.patch("duel_module.PortalDuel.ClickUtils.click_by_location")
    @mock.patch("duel_module.PortalDuel.ClickUtils.click_by_img")
    @mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location")
    def test_prepare_reuses_existing_portal_button(self, locate, click_image, click_location):
        self.config.portal_duel_return_to_world = False
        button = object()
        dialog_visible = False

        def locate_image(image, **kwargs):
            if image == PortalConstants.portal_duel_img:
                return button
            if image == CommonConstants.dialog_mark_img and dialog_visible:
                return object()
            return None

        def start_dialog(location):
            nonlocal dialog_visible
            dialog_visible = True

        locate.side_effect = locate_image
        click_location.side_effect = start_dialog
        for _ in range(2):
            dialog_visible = False
            self.duel.prepare()
        click_image.assert_not_called()
        self.assertEqual(click_location.call_args_list, [mock.call(button), mock.call(button)])

    def _run_after_duel(self, locate_image, reward=False, end_reward=True, click_image=None):
        with mock.patch("duel_module.BaseDuel.ClickUtils.get_img_location", side_effect=locate_image), \
                mock.patch("duel_module.BaseDuel.ClickUtils.click_by_img", side_effect=click_image) as click, \
                mock.patch("duel_module.BaseDuel.ClickUtils.click_by_location") as click_location, \
                mock.patch("duel_module.BaseDuel.DuelUtils.if_exist_reward", return_value=reward), \
                mock.patch("duel_module.BaseDuel.DuelUtils.if_exist_end_reward", return_value=end_reward), \
                mock.patch("duel_module.BaseDuel.DuelUtils.get_hao_loc", return_value=None):
            self.duel.after_duel()
        return click, click_location

    @mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location")
    def test_portal_button_falls_back_when_old_template_does_not_match(self, locate):
        button = object()
        fallback_image = PortalConstants.portal_duel_imgs[1]
        locate.side_effect = lambda image, **kwargs: button if image == fallback_image else None
        self.assertIs(self.duel._get_portal_duel_loc(), button)
        self.config.portal_duel_return_to_world = False
        self.assertTrue(self.duel._keep_post_duel_page())

    @mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location")
    def test_portal_does_not_accept_auto_duel_button(self, locate):
        locate.side_effect = lambda image, **kwargs: (
            object() if "auto duel" in image else None
        )
        self.assertIsNone(self.duel._get_portal_duel_loc())
        self.config.portal_duel_return_to_world = False
        self.assertFalse(self.duel._keep_post_duel_page())

    @mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location")
    def test_final_option_blocks_completion_with_background_portal_button(self, locate):
        self.config.portal_duel_return_to_world = False
        locate.side_effect = lambda image, **kwargs: (
            object() if image in (
                PortalConstants.portal_auto_duel_imgs[0], PortalConstants.portal_duel_img,
            ) else None
        )

        self.assertFalse(self.duel._keep_post_duel_page())

    @mock.patch("duel_module.PortalDuel.ClickUtils.click_by_location")
    @mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location")
    def test_prepare_final_option_takes_priority_over_dialog_and_background_entry(self, locate, click):
        auto_button = object()
        self.runtime_context.duel_loc = object()
        locate.side_effect = lambda image, **kwargs: (
            auto_button if image == PortalConstants.portal_auto_duel_imgs[1]
            else object() if image in (
                CommonConstants.dialog_mark_img, PortalConstants.portal_duel_img,
                PortalConstants.portal_img,
            ) else None
        )

        self.duel.prepare()

        self.assertIs(self.runtime_context.duel_loc, auto_button)
        self.assertTrue(self.runtime_context.duel_success_flag)
        click.assert_not_called()

    @mock.patch("duel_module.PortalDuel.ClickUtils.click_by_location")
    @mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location")
    def test_prepare_does_not_reuse_entry_coordinates_after_page_becomes_unknown(self, locate, click):
        button = object()
        ready = True

        def locate_image(image, **kwargs):
            return button if ready and image == PortalConstants.portal_duel_img else None

        def lose_page(location):
            nonlocal ready
            ready = False

        locate.side_effect = locate_image
        click.side_effect = lose_page
        self.runtime_context.duel_loc = object()
        with self.assertRaisesRegex(RuntimeError, "未进入对话或最终决斗选项"):
            self.duel.prepare()

        click.assert_called_once_with(button)
        self.assertIsNone(self.runtime_context.duel_loc)
        self.assertFalse(self.runtime_context.duel_success_flag)

    @mock.patch("duel_module.PortalDuel.ClickUtils.click_by_location")
    @mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location")
    def test_prepare_bounds_retries_when_entry_click_does_not_progress(self, locate, click):
        button = object()
        locate.side_effect = lambda image, **kwargs: (
            button if image == PortalConstants.portal_duel_img else None
        )
        with self.assertRaisesRegex(RuntimeError, "未进入对话或最终决斗选项"):
            self.duel.prepare()
        self.assertEqual(click.call_args_list, [mock.call(button)] * 20)
        self.assertFalse(self.runtime_context.duel_success_flag)

    def test_same_instance_runs_dialogue_then_skipped_dialogue_through_inherited_lifecycle(self):
        self.config.portal_duel_return_to_world = False
        ready_button, auto_button, end_button = object(), object(), object()
        state = "ready"
        started_rounds = 0
        actions = []

        def locate(image, **kwargs):
            if state == "ready" and image == PortalConstants.portal_duel_img:
                return ready_button
            if state == "dialogue" and image == CommonConstants.dialog_mark_img:
                return object()
            if state == "final" and image == PortalConstants.portal_auto_duel_imgs[0]:
                return auto_button
            if state == "battle" and image == CommonConstants.end_duel_img:
                return end_button
            if state == "result" and image == CommonConstants.next_step_img:
                return object()
            return None

        def click_location(location):
            nonlocal state, started_rounds
            if state == "ready":
                self.assertIs(location, ready_button)
                actions.append("entry")
                state = "dialogue" if started_rounds == 0 else "final"
            elif state == "final":
                self.assertIs(location, auto_button)
                actions.append("start")
                started_rounds += 1
                state = "battle"
            elif state == "battle":
                self.assertIs(location, end_button)
                state = "result"
            else:
                self.fail(f"Unexpected click in {state}")
            return True

        def click_image(image):
            nonlocal state
            if state == "dialogue":
                self.assertEqual(image, CommonConstants.dialog_mark_img)
                actions.append("dialogue")
                state = "final"
            elif state == "result":
                self.assertEqual(image, CommonConstants.next_step_img)
                actions.append("result")
                state = "ready"
            else:
                self.fail(f"Unexpected image click in {state}")
            return True

        with mock.patch("duel_module.BaseDuel.ClickUtils.get_img_location", side_effect=locate), \
                mock.patch("duel_module.BaseDuel.ClickUtils.click_by_location", side_effect=click_location), \
                mock.patch("duel_module.BaseDuel.ClickUtils.click_by_img", side_effect=click_image), \
                mock.patch("duel_module.BaseDuel.DuelUtils.get_duel_logo_loc", side_effect=lambda: auto_button if state == "final" else None), \
                mock.patch("duel_module.BaseDuel.DuelUtils.get_all_duel_logo_locs", side_effect=lambda: [auto_button] if state == "final" else []), \
                mock.patch("duel_module.BaseDuel.DuelUtils.if_exist_reward", side_effect=lambda: state == "result"), \
                mock.patch("duel_module.BaseDuel.DuelUtils.if_exist_end_reward", side_effect=lambda: state == "ready"), \
                mock.patch("duel_module.BaseDuel.DuelUtils.get_hao_loc", return_value=None):
            for _ in range(2):
                self.duel.duel()
                self.assertEqual(state, "ready")
                self.assertTrue(self.runtime_context.duel_success_flag)
                self.assertIsNone(self.runtime_context.duel_loc)

        self.assertEqual(started_rounds, 2)
        self.assertEqual(actions, ["entry", "dialogue", "start", "result", "entry", "start", "result"])

    @mock.patch("duel_module.PortalDuel.ClickUtils.click_by_location")
    @mock.patch("duel_module.PortalDuel.ClickUtils.click_by_img")
    @mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location", return_value=None)
    def test_prepare_stops_after_twenty_attempts_when_page_is_unknown(self, locate, click_image, click_location):
        with self.assertRaisesRegex(RuntimeError, "未识别到传送门入口或决斗按钮"):
            self.duel.prepare()
        self.assertFalse(self.runtime_context.duel_success_flag)
        click_image.assert_not_called()
        click_location.assert_not_called()
        from util import CommonUtils
        self.assertEqual(CommonUtils.click_retry.call_count, 20)

    @mock.patch("duel_module.PortalDuel.ClickUtils.click_by_location")
    @mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location")
    def test_prepare_checks_button_before_clicking_portal_entry(self, locate, click):
        portal_button, duel_button = object(), object()
        opened = False
        dialog_visible = False

        def locate_image(image, **kwargs):
            if image == PortalConstants.portal_img:
                return portal_button
            if image == PortalConstants.portal_duel_imgs[1] and opened:
                return duel_button
            if image == CommonConstants.dialog_mark_img and dialog_visible:
                return object()
            return None

        def click_button(button):
            nonlocal opened, dialog_visible
            if button is portal_button:
                opened = True
            elif button is duel_button:
                dialog_visible = True

        locate.side_effect = locate_image
        click.side_effect = click_button
        self.duel.prepare()
        self.assertEqual(click.call_args_list, [mock.call(portal_button), mock.call(duel_button)])

    def test_stay_stops_before_back_even_when_reward_end_is_not_detected(self):
        self.config.portal_duel_return_to_world = False
        click, click_location = self._run_after_duel(
            lambda image, **kwargs: object() if image in (
                PortalConstants.portal_duel_img, CommonConstants.back_img
            ) else None,
            reward=False, end_reward=False,
        )
        click.assert_not_called()
        click_location.assert_not_called()
        self.assertTrue(self.runtime_context.duel_success_flag)

    def test_stay_rechecks_after_reward_next_before_back(self):
        self.config.portal_duel_return_to_world = False
        portal_visible = False

        def locate(image, **kwargs):
            if image == PortalConstants.portal_duel_img:
                return object() if portal_visible else None
            if image in (CommonConstants.next_step_img, CommonConstants.back_img):
                return object()
            return None

        def advance(image):
            nonlocal portal_visible
            portal_visible = True
            return True

        click, click_location = self._run_after_duel(locate, end_reward=False, click_image=advance)
        click.assert_called_once_with(CommonConstants.next_step_img)
        click_location.assert_not_called()

    def test_return_enabled_exits_portal(self):
        portal_visible = True

        def locate(image, **kwargs):
            if image in (PortalConstants.portal_duel_img, CommonConstants.back_img) and portal_visible:
                return object()
            return None

        def back(image):
            nonlocal portal_visible
            if image == CommonConstants.back_img:
                portal_visible = False
                return True
            return False

        click, _ = self._run_after_duel(locate, click_image=back)
        self.assertIn(mock.call(CommonConstants.back_img), click.call_args_list)
        self.assertFalse(portal_visible)

    def test_periodic_returns_across_two_cycles_and_incomplete_batch(self):
        for enabled, interval, expected in (
            (True, 1, [True] * 7),
            (True, 3, [False, False, True, False, False, True, False]),
            (False, 3, [False] * 7),
        ):
            with self.subTest(enabled=enabled, interval=interval):
                self.config.portal_duel_return_to_world = enabled
                self.config.portal_duel_return_every = interval
                self.duel.completed_duels = 0
                actual = []
                for _ in range(7):
                    portal_visible = True

                    def locate(image, **kwargs):
                        if portal_visible and image in (
                            PortalConstants.portal_duel_img, CommonConstants.back_img
                        ):
                            return object()
                        return None

                    def click(image):
                        nonlocal portal_visible
                        if image == CommonConstants.back_img:
                            portal_visible = False
                            return True
                        return False

                    self._run_after_duel(locate, click_image=click)
                    actual.append(not portal_visible)
                self.assertEqual(actual, expected)
                self.assertEqual(self.duel.completed_duels, 7)
                self.assertEqual(PortalDuel(self.config, self.runtime_context).completed_duels, 0)

    def test_settlement_predicate_is_fixed_and_does_not_increment(self):
        self.config.portal_duel_return_every = 3
        decisions = []

        def settle():
            decisions.append([self.duel._keep_post_duel_page() for _ in range(6)])
            self.assertEqual(self.duel.completed_duels, len(decisions) - 1)

        with mock.patch("duel_module.BaseDuel.BaseDuel.after_duel", side_effect=settle), \
                mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location") as locate:
            locate.side_effect = lambda image, **kwargs: (
                object() if image == PortalConstants.portal_duel_img else None
            )
            for _ in range(6):
                self.duel.after_duel()
        self.assertEqual(decisions, [[True] * 6, [True] * 6, [False] * 6] * 2)

    def test_settings_changes_apply_next_round_without_reusing_previous_decision(self):
        self.config.portal_duel_return_every = 3
        self.duel.completed_duels = 2
        decisions = []

        def settle():
            # Saving settings during settlement must not change this round's
            # return choice, but the next round must use the new settings.
            self.config.portal_duel_return_to_world = False
            self.config.portal_duel_return_every = 1
            decisions.append([self.duel._keep_post_duel_page() for _ in range(3)])

        with mock.patch("duel_module.BaseDuel.BaseDuel.after_duel", side_effect=settle), \
                mock.patch.object(self.duel, "_get_portal_auto_duel_loc", return_value=None), \
                mock.patch.object(self.duel, "_get_portal_duel_loc", return_value=object()), \
                mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location", return_value=None):
            self.duel.after_duel()
            self.assertIsNone(self.duel._return_this_round)
            self.assertEqual(self.duel.completed_duels, 3)
            self.duel.after_duel()

        self.assertEqual(decisions, [[False] * 3, [True] * 3])
        self.assertEqual(self.duel.completed_duels, 4)
        self.assertIsNone(self.duel._return_this_round)

    def test_failed_insufficient_and_raised_rounds_do_not_count(self):
        self.config.portal_duel_return_every = 3
        with mock.patch("duel_module.BaseDuel.BaseDuel.after_duel") as settle:
            self.runtime_context.duel_success_flag = False
            self.duel.after_duel()
            self.runtime_context.duel_success_flag = True
            self.duel.insufficient_items = True
            self.duel.after_duel()
            settle.assert_not_called()
            self.duel.insufficient_items = False
            for error in (RuntimeError("failed"), TaskCancelled()):
                settle.side_effect = error
                with self.assertRaises(type(error)):
                    self.duel.after_duel()
                self.assertEqual(self.duel.completed_duels, 0)
                self.assertIsNone(self.duel._return_this_round)
            settle.side_effect = lambda: setattr(self.runtime_context, "duel_success_flag", False)
            self.duel.after_duel()
        self.assertEqual(self.duel.completed_duels, 0)
        # Failures did not consume either of the two stay rounds before return 3.
        self.runtime_context.duel_success_flag = True
        for completed in (1, 2):
            self._run_after_duel(lambda image, **kwargs: (
                object() if image == PortalConstants.portal_duel_img else None
            ))
            self.assertEqual(self.duel.completed_duels, completed)
        with mock.patch("duel_module.BaseDuel.BaseDuel.after_duel") as settle:
            self.duel.after_duel()
            settle.assert_called_once_with()
        self.assertEqual(self.duel.completed_duels, 3)

    def test_stay_exits_result_overlay_but_not_portal(self):
        self.config.portal_duel_return_to_world = False
        portal_visible = False

        def locate(image, **kwargs):
            if image == CommonConstants.back_img:
                return object()
            if image == PortalConstants.portal_duel_img and portal_visible:
                return object()
            return None

        def back(image):
            nonlocal portal_visible
            if image == CommonConstants.back_img:
                portal_visible = True
                return True
            return False

        click, _ = self._run_after_duel(locate, click_image=back)
        self.assertEqual(click.call_args_list.count(mock.call(CommonConstants.back_img)), 1)
        self.assertTrue(portal_visible)

    @mock.patch("duel_module.PortalDuel.ClickUtils.click_by_img")
    @mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location")
    def test_insufficient_items_takes_priority_over_background_duel_button(self, locate, click):
        self.config.portal_duel_return_to_world = False
        locate.side_effect = lambda image, **kwargs: object() if image in (
            PortalConstants.insufficient_items_img, PortalConstants.portal_duel_img,
            PortalConstants.portal_auto_duel_imgs[0],
        ) else None
        self.duel.prepare()
        self.assertTrue(self.duel.insufficient_items)
        self.assertFalse(self.runtime_context.duel_success_flag)
        click.assert_not_called()

    def test_stay_continues_dialog_before_accepting_background_button(self):
        self.config.portal_duel_return_to_world = False
        dialog_visible = True

        def locate(image, **kwargs):
            if image == PortalConstants.portal_duel_img:
                return object()
            if image == CommonConstants.dialog_mark_img and dialog_visible:
                return object()
            return None

        def advance(image):
            nonlocal dialog_visible
            dialog_visible = False
            return True

        click, _ = self._run_after_duel(locate, click_image=advance)
        click.assert_called_once_with(CommonConstants.dialog_mark_img)

    def test_exhaustion_after_settlement_stops_before_any_back_or_background_input(self):
        for return_to_world in (True, False):
            for reward, end_reward in ((False, True), (True, False)):
                with self.subTest(return_to_world=return_to_world, reward=reward):
                    self.duel.insufficient_items = False
                    self.runtime_context.duel_success_flag = True
                    self.config.portal_duel_return_to_world = return_to_world
                    click, click_location = self._run_after_duel(
                        lambda image, **kwargs: object() if image in (
                            PortalConstants.insufficient_items_img,
                            PortalConstants.portal_duel_img,
                            CommonConstants.back_img,
                        ) else None,
                        reward=reward, end_reward=end_reward,
                    )
                    self.assertTrue(self.duel.insufficient_items)
                    self.assertFalse(self.runtime_context.duel_success_flag)
                    self.assertEqual(self.duel.completed_duels, 0)
                    click.assert_not_called()
                    click_location.assert_not_called()

    def test_exhaustion_on_final_confirmation_is_not_a_return_page_error(self):
        self.config.portal_duel_return_to_world = False
        with mock.patch("duel_module.BaseDuel.BaseDuel.after_duel"), \
                mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location") as locate:
            locate.side_effect = lambda image, **kwargs: (
                object() if image == PortalConstants.insufficient_items_img else None
            )
            self.duel.after_duel()
        self.assertTrue(self.duel.insufficient_items)
        self.assertEqual(self.duel.completed_duels, 0)

    def test_stay_requires_positive_portal_confirmation(self):
        self.config.portal_duel_return_to_world = False
        with mock.patch("duel_module.PortalDuel.task_sleep") as wait:
            with self.assertRaisesRegex(RuntimeError, "未确认返回传送门.*超时"):
                self._run_after_duel(lambda image, **kwargs: None)
        self.assertEqual(wait.call_args_list, [mock.call(1)] * 30)
        self.assertFalse(self.runtime_context.duel_success_flag)
        self.assertEqual(self.duel.completed_duels, 0)
        self.assertIsNone(self.duel._return_this_round)

    def test_stay_waits_for_slow_portal_return_without_background_input(self):
        self.config.portal_duel_return_to_world = False
        for delay in (0, 1, 12, 30):
            with self.subTest(delay=delay):
                self.duel.completed_duels = 0
                self.runtime_context.duel_success_flag = True
                elapsed = 0

                def advance(seconds):
                    nonlocal elapsed
                    elapsed += seconds

                def locate(image, **kwargs):
                    if elapsed >= delay and image == PortalConstants.portal_duel_img:
                        return object()
                    return None

                with mock.patch("duel_module.PortalDuel.task_sleep", side_effect=advance):
                    click, click_location = self._run_after_duel(locate)
                self.assertEqual(elapsed, delay)
                self.assertTrue(self.runtime_context.duel_success_flag)
                self.assertEqual(self.duel.completed_duels, 1)
                self.assertIsNone(self.duel._return_this_round)
                click.assert_not_called()
                click_location.assert_not_called()

    def test_stay_detects_exhaustion_after_loading_delay(self):
        self.config.portal_duel_return_to_world = False
        with mock.patch("duel_module.PortalDuel.task_sleep") as wait:
            click, click_location = self._run_after_duel(
                lambda image, **kwargs: object() if wait.call_count >= 3 and image in (
                    PortalConstants.insufficient_items_img,
                    PortalConstants.portal_duel_img,
                    CommonConstants.back_img,
                ) else None
            )
        self.assertEqual(wait.call_count, 3)
        self.assertTrue(self.duel.insufficient_items)
        self.assertFalse(self.runtime_context.duel_success_flag)
        self.assertEqual(self.duel.completed_duels, 0)
        click.assert_not_called()
        click_location.assert_not_called()

    def test_stay_return_wait_can_be_cancelled(self):
        self.config.portal_duel_return_to_world = False
        with mock.patch("duel_module.PortalDuel.task_sleep", side_effect=TaskCancelled()):
            with self.assertRaises(TaskCancelled):
                self._run_after_duel(lambda image, **kwargs: None)
        self.assertEqual(self.duel.completed_duels, 0)
        self.assertIsNone(self.duel._return_this_round)

    def test_stay_return_wait_propagates_capture_failure(self):
        self.config.portal_duel_return_to_world = False
        with mock.patch("duel_module.PortalDuel.task_sleep") as wait:
            def locate(image, **kwargs):
                if wait.called:
                    raise OSError("capture failed")
                return None

            with self.assertRaisesRegex(OSError, "capture failed"):
                self._run_after_duel(locate)
        self.assertFalse(self.runtime_context.duel_success_flag)
        self.assertEqual(self.duel.completed_duels, 0)
        self.assertIsNone(self.duel._return_this_round)

    def test_return_enabled_keeps_special_event_detection(self):
        self.config.if_special_event_duel = True
        self.config.portal_duel_return_every = 3
        self.duel.completed_duels = 2
        with mock.patch("duel_module.BaseDuel.EventUtils.if_exist_activity", return_value=True), \
                mock.patch("duel_module.BaseDuel.EventUtils.get_activity_file_name", return_value="event.png"):
            click, _ = self._run_after_duel(lambda image, **kwargs: None)
        self.assertEqual(self.runtime_context.special_event_file_name, "event.png")
        self.assertEqual(self.duel.completed_duels, 3)
        click.assert_not_called()

    @mock.patch("duel_module.PortalDuel.ClickUtils.get_img_location", side_effect=OSError("capture failed"))
    def test_stay_detector_failure_does_not_mark_success(self, locate):
        self.config.portal_duel_return_to_world = False
        with self.assertRaises(OSError):
            self.duel._keep_post_duel_page()
        self.assertFalse(self.runtime_context.duel_success_flag)


class PortalSettingsGUITest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.config_path = Path(self.temporary_directory.name) / "config.txt"
        self.gui = YugiohGUI.__new__(YugiohGUI)
        self.gui.config = Config(str(self.config_path))
        for variable, value in (
            ("duel_type", "portal_duel"), ("duel_times", "2"),
            ("use_duel_orb", False), ("duel_orb_count", "1"),
            ("if_special_event_duel", False), ("portal_return_to_world", False),
            ("portal_return_every", "3"),
            ("duelist_road_switch_area", True), ("duelist_road_laps_before_switch", "2"),
            ("rescue_duel_summons_per_rescue", "1"),
            ("rescue_duel_use_duel_disk", False),
            ("portal_clean_passer_on_insufficient_items", True),
            ("special_event_return_world_idx", "1"), ("portal_return_world_idx", "1"),
            ("passer_return_world_idx", "1"), ("card_convert_rarity", "R"),
        ):
            setattr(self.gui, variable, mock.Mock(get=mock.Mock(return_value=value)))
        self.gui.master = mock.Mock()
        self.gui._set_task_buttons = mock.Mock()
        self.gui.duel_thread = None
        self.gui.stop_event = threading.Event()

    def test_save_ui_persists_stay_option(self):
        self.assertTrue(self.gui._save_ui_settings())
        self.assertFalse(Config(str(self.config_path)).portal_duel_return_to_world)

    def test_enabled_interval_save_and_reload(self):
        self.gui.portal_return_to_world.get.return_value = True
        self.assertTrue(self.gui._save_ui_settings())
        loaded = Config(str(self.config_path))
        self.assertTrue(loaded.portal_duel_return_to_world)
        self.assertEqual(loaded.portal_duel_return_every, 3)

    @mock.patch("gui.YugiohGUI.messagebox.showerror")
    @mock.patch("gui.YugiohGUI.threading.Thread")
    def test_invalid_enabled_interval_prevents_save_and_start(self, thread_type, show_error):
        self.gui.portal_return_to_world.get.return_value = True
        for value in ("", "abc", "0", "-1", "1.5"):
            with self.subTest(value=value):
                self.gui.portal_return_every.get.return_value = value
                self.assertFalse(self.gui._save_ui_settings(show_validation_error=True))
                self.gui.run_duel()
                self.assertFalse(self.config_path.exists())
        thread_type.assert_not_called()
        self.assertEqual(show_error.call_count, 10)

    @mock.patch("gui.YugiohGUI.messagebox.showerror")
    @mock.patch("gui.YugiohGUI.threading.Thread")
    def test_disabled_invalid_interval_retains_last_valid_value(self, thread_type, show_error):
        self.gui.config.portal_duel_return_every = 4
        self.gui.portal_return_every.get.return_value = "unfinished"
        self.assertTrue(self.gui._save_ui_settings(show_validation_error=True))
        self.gui.run_duel()
        loaded = Config(str(self.config_path))
        self.assertFalse(loaded.portal_duel_return_to_world)
        self.assertEqual(loaded.portal_duel_return_every, 4)
        thread_type.return_value.start.assert_called_once_with()
        show_error.assert_not_called()

    @mock.patch("gui.YugiohGUI.threading.Thread")
    def test_start_syncs_option_before_worker_launch(self, thread_type):
        self.gui.portal_return_to_world.get.return_value = True
        self.gui.run_duel()
        self.assertTrue(self.gui.config.portal_duel_return_to_world)
        self.assertEqual(Config(str(self.config_path)).portal_duel_return_every, 3)
        thread_type.return_value.start.assert_called_once_with()

    @mock.patch("gui.YugiohGUI.tk.Entry")
    @mock.patch("gui.YugiohGUI.tk.Frame")
    @mock.patch("gui.YugiohGUI.tk.Label")
    @mock.patch("gui.YugiohGUI.tk.Checkbutton")
    def test_portal_panel_exposes_return_checkbox(self, checkbox, label, frame, entry):
        self.gui.task_config_frame = mock.Mock()
        self.gui.task_config_frame.winfo_children.return_value = []
        self.gui._add_special_event_config = mock.Mock()
        self.gui.update_task_config()
        self.assertEqual(checkbox.call_args_list[0].kwargs["variable"], self.gui.portal_return_to_world)
        self.assertEqual(entry.call_args.kwargs["textvariable"], self.gui.portal_return_every)
        entry.return_value.configure.assert_called_with(state="disabled")
        self.gui.portal_return_to_world.get.return_value = True
        checkbox.call_args_list[0].kwargs["command"]()
        entry.return_value.configure.assert_called_with(state="normal")


class PortalDuelGUITest(unittest.TestCase):
    def setUp(self):
        self.gui = YugiohGUI.__new__(YugiohGUI)
        self.gui.config = SimpleNamespace(
            portal_duel_clean_passer_on_insufficient_items=True,
            yugioh_auto_duel_feishu_webhook_url="https://example.test/hook/project",
        )
        self.gui.runtime_context = SimpleNamespace()
        self.gui.stop_flag = False
        self.gui.stop_event = threading.Event()

    def test_insufficient_items_stops_and_notifies_once_without_passer_cleanup(self):
        for legacy_cleanup in (True, False):
            for delivery_ok in (True, False):
                with self.subTest(cleanup=legacy_cleanup, delivery=delivery_ok):
                    self.setUp()
                    self.gui.config.portal_duel_clean_passer_on_insufficient_items = legacy_cleanup
                    with mock.patch("gui.YugiohGUI.PortalDuel") as portal_type, \
                            mock.patch("gui.YugiohGUI.PasserDuelV2") as passer_type, \
                            mock.patch("gui.YugiohGUI.create_watchdog") as timer_type, \
                            mock.patch("gui.YugiohGUI.send_feishu_alert") as alert:
                        portal = portal_type.return_value
                        portal.insufficient_items = False

                        def exhaust_on_second_round():
                            portal.insufficient_items = portal.duel.call_count == 2

                        def deliver(message, webhook):
                            self.assertTrue(self.gui.stop_flag)
                            self.assertTrue(self.gui.stop_event.is_set())
                            self.assertIn("任务类型：传送门决斗", message)
                            self.assertIn("钥匙或活动物品数量不足", message)
                            self.assertIn("第 2 次", message)
                            self.assertIn("发生时间：", message)
                            self.assertEqual(webhook, self.gui.config.yugioh_auto_duel_feishu_webhook_url)
                            return delivery_ok

                        portal.duel.side_effect = exhaust_on_second_round
                        alert.side_effect = deliver
                        self.gui.worker_portal_duel("传送门决斗", 1000)
                        self.assertEqual(portal.duel.call_count, 2)
                        alert.assert_called_once()
                        passer_type.assert_not_called()
                        self.assertEqual(timer_type.call_count, 2)
                        self.assertEqual(timer_type.return_value.cancel.call_count, 2)
                        # A late timer cannot produce another notification.
                        call = timer_type.call_args
                        call.args[1](*call.kwargs["args"])
                        alert.assert_called_once()

    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    @mock.patch("gui.YugiohGUI.create_watchdog")
    @mock.patch("gui.YugiohGUI.PortalDuel")
    def test_worker_starts_and_cancels_watchdog_for_normal_run(
        self,
        portal_duel_type,
        timer_type,
        send_alert,
    ):
        portal_duel_type.return_value.insufficient_items = False

        self.gui.worker_portal_duel("传送门决斗", 1)

        self.assertEqual(timer_type.call_args.args[0], 300)
        timer_type.return_value.start.assert_called_once_with()
        timer_type.return_value.cancel.assert_called_once_with()
        send_alert.assert_not_called()

    @mock.patch("gui.YugiohGUI.create_watchdog")
    @mock.patch("gui.YugiohGUI.PortalDuel")
    def test_worker_cancels_watchdog_when_duel_raises(
        self,
        portal_duel_type,
        timer_type,
    ):
        portal_duel_type.return_value.duel.side_effect = RuntimeError("测试异常")

        with self.assertRaises(RuntimeError):
            self.gui.worker_portal_duel("传送门决斗", 1)

        timer_type.return_value.cancel.assert_called_once_with()

    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    def test_timeout_callback_alerts_once_and_requests_stop(self, send_alert):
        send_alert.return_value = False
        completed_event = threading.Event()
        timeout_event = threading.Event()
        state_lock = threading.Lock()

        self.gui._handle_portal_duel_timeout(
            "传送门决斗",
            2,
            completed_event,
            timeout_event,
            state_lock,
        )
        self.gui._handle_portal_duel_timeout(
            "传送门决斗",
            2,
            completed_event,
            timeout_event,
            state_lock,
        )

        self.assertTrue(self.gui.stop_flag)
        self.assertTrue(self.gui.stop_event.is_set())
        self.assertTrue(timeout_event.is_set())
        send_alert.assert_called_once()
        self.assertIn("300 秒", send_alert.call_args.args[0])
        self.assertIn("发生时间：", send_alert.call_args.args[0])

    @mock.patch("gui.YugiohGUI.send_feishu_alert")
    def test_completed_run_ignores_late_timeout_callback(self, send_alert):
        completed_event = threading.Event()
        completed_event.set()

        self.gui._handle_portal_duel_timeout(
            "传送门决斗",
            1,
            completed_event,
            threading.Event(),
            threading.Lock(),
        )

        self.assertFalse(self.gui.stop_flag)
        self.assertFalse(self.gui.stop_event.is_set())
        send_alert.assert_not_called()


if __name__ == "__main__":
    unittest.main()
