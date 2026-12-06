"""Real Tk settings tests; game capture, input and task threads are mocked."""

import io
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from config.Config import Config
from config.RuntimeContext import RuntimeContext
from gui.YugiohGUI import YugiohGUI


class RescueGUITest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk unavailable: {exc}")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.config_path = Path(self.directory.name) / "config.txt"
        self.config = Config(str(self.config_path))
        self.config.duel_type = "rescue_duel"
        self.saved_stdout = sys.stdout
        self.gui = YugiohGUI(self.root, self.config, RuntimeContext())
        sys.stdout = self.saved_stdout
        self.addCleanup(setattr, sys, "stdout", self.saved_stdout)
        self.error = self.enterContext(mock.patch("gui.YugiohGUI.messagebox.showerror"))
        self.info = self.enterContext(mock.patch("gui.YugiohGUI.messagebox.showinfo"))

    def test_real_entry_is_rescue_only_and_retains_edit_after_switch(self):
        entry = self.gui.rescue_summons_entry
        self.assertIsInstance(entry, tk.Entry)
        self.assertEqual(entry.get(), "1")
        self.assertEqual(entry.winfo_manager(), "pack")
        self.assertEqual(str(entry.cget("textvariable")), str(self.gui.rescue_duel_summons_per_rescue))
        entry.delete(0, tk.END)
        entry.insert(0, "3")

        self.gui.duel_type.set("passer_duel")
        self.assertFalse(entry.winfo_exists())
        self.gui.duel_type.set("rescue_duel")
        self.assertEqual(self.gui.rescue_summons_entry.get(), "3")

    def test_real_save_button_persists_and_reloads(self):
        self.gui.rescue_duel_summons_per_rescue.set("3")
        self.gui.rescue_duel_disk_checkbox.invoke()
        self.gui.save_button.invoke()
        self.error.assert_not_called()
        self.info.assert_called_once()
        self.assertEqual(Config(str(self.config_path)).rescue_duel_summons_per_rescue, 3)
        self.assertTrue(Config(str(self.config_path)).rescue_duel_use_duel_disk)
        self.assertIn(
            "rescue_duel_summons_per_rescue = 3",
            self.config_path.read_text(encoding="utf-8"),
        )

        second_root = tk.Toplevel(self.root)
        second_root.withdraw()
        restored = YugiohGUI(second_root, Config(str(self.config_path)), RuntimeContext())
        sys.stdout = self.saved_stdout
        self.assertEqual(restored.rescue_summons_entry.get(), "3")
        self.assertTrue(restored.rescue_duel_use_duel_disk.get())
        restored.rescue_duel_disk_checkbox.invoke()
        restored.save_button.invoke()
        self.assertFalse(Config(str(self.config_path)).rescue_duel_use_duel_disk)

    def test_disk_checkbox_is_rescue_only_and_retains_toggle_after_switch(self):
        checkbox = self.gui.rescue_duel_disk_checkbox
        self.assertIsInstance(checkbox, tk.Checkbutton)
        self.assertEqual(checkbox.cget("text"), "高级副本使用决斗盘")
        self.assertEqual(checkbox.winfo_manager(), "pack")
        self.assertFalse(self.gui.rescue_duel_use_duel_disk.get())
        checkbox.invoke()
        self.assertTrue(self.gui.rescue_duel_use_duel_disk.get())

        self.gui.duel_type.set("passer_duel")
        self.assertFalse(checkbox.winfo_exists())
        self.gui.save_button.invoke()
        self.assertTrue(Config(str(self.config_path)).rescue_duel_use_duel_disk)
        self.gui.duel_type.set("rescue_duel")
        self.assertTrue(self.gui.rescue_duel_use_duel_disk.get())
        self.assertTrue(self.gui.rescue_duel_disk_checkbox.winfo_exists())

    def test_close_persists_disk_choice_without_starting_a_task(self):
        self.gui.rescue_duel_disk_checkbox.invoke()
        with mock.patch.object(self.gui, "_request_stop") as stop, \
                mock.patch.object(self.root, "destroy") as destroy:
            self.gui._on_close()
        stop.assert_called_once_with()
        destroy.assert_called_once_with()
        self.assertTrue(Config(str(self.config_path)).rescue_duel_use_duel_disk)
        self.assertIsNone(self.gui.duel_thread)

    def test_invalid_save_does_not_change_existing_file(self):
        self.config.rescue_duel_summons_per_rescue = 2
        self.config.save()
        original = self.config_path.read_bytes()
        for value in ("", "0", "-2", "abc", "1.5"):
            with self.subTest(value=value):
                self.error.reset_mock()
                self.gui.rescue_duel_summons_per_rescue.set(value)
                self.gui.save_button.invoke()
                self.error.assert_called_once()
                self.assertEqual(self.config_path.read_bytes(), original)
                self.assertEqual(self.config.rescue_duel_summons_per_rescue, 2)
        self.info.assert_not_called()

    @mock.patch("gui.YugiohGUI.threading.Thread")
    def test_invalid_start_does_not_save_or_launch(self, thread):
        with mock.patch.object(self.config, "save") as save:
            for value in ("", "0", "-2", "abc", "1.5"):
                with self.subTest(value=value):
                    self.error.reset_mock()
                    self.gui.rescue_duel_summons_per_rescue.set(value)
                    self.gui.start_button.invoke()
                    self.error.assert_called_once()
                    self.assertIsNone(self.gui.duel_thread)
            save.assert_not_called()
        thread.assert_not_called()

    @mock.patch("gui.YugiohGUI.threading.Thread")
    def test_valid_start_saves_count_and_preserves_total_battle_limit(self, thread):
        self.gui.rescue_duel_summons_per_rescue.set("3")
        self.gui.rescue_duel_disk_checkbox.invoke()
        self.gui.duel_times.set("4")
        with mock.patch.object(self.gui, "_wait_for_thread_stop"):
            self.gui.start_button.invoke()
        self.error.assert_not_called()
        self.assertEqual(Config(str(self.config_path)).rescue_duel_summons_per_rescue, 3)
        self.assertTrue(Config(str(self.config_path)).rescue_duel_use_duel_disk)
        self.assertEqual(thread.call_args.kwargs["args"][2], 4)
        self.assertEqual(thread.call_args.kwargs["args"][0], self.gui.worker_rescue_duel)
        thread.return_value.start.assert_called_once()
        self.gui.task_control.finish()

    @mock.patch("gui.YugiohGUI.RescueDuel")
    def test_worker_keeps_one_instance_and_counts_each_completed_battle(self, rescue):
        self.gui.worker_rescue_duel("救援决斗", 4)
        rescue.assert_called_once_with(self.config, self.gui.runtime_context)
        self.assertEqual(rescue.return_value.work.call_count, 4)

    @mock.patch("gui.YugiohGUI.RescueDuel")
    def test_failed_battle_stops_worker_without_reporting_completion(self, rescue):
        rescue.return_value.work.side_effect = [None, RuntimeError("failed")]
        output = io.StringIO()
        with mock.patch("sys.stdout", output):
            with self.assertRaisesRegex(RuntimeError, "failed"):
                self.gui.worker_rescue_duel("救援决斗", 4)
        self.assertEqual(rescue.return_value.work.call_count, 2)
        self.assertIn("第 1 次 救援决斗 结束", output.getvalue())
        self.assertNotIn("第 2 次 救援决斗 结束", output.getvalue())


if __name__ == "__main__":
    unittest.main()
