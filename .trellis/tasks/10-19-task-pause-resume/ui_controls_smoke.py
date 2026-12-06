"""Exercise real Tk controls with simulated workers and temporary settings only."""

import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import tkinter as tk
from unittest import mock

TASK_DIR = Path(__file__).resolve().parent
PROJECT_DIR = TASK_DIR.parents[2] / "yugioh_auto_duel"
sys.path.insert(0, str(PROJECT_DIR))

from config.Config import Config
from config.RuntimeContext import RuntimeContext
from gui.YugiohGUI import YugiohGUI
from util.TaskControl import checkpoint, sleep


class SmokeGUI(YugiohGUI):
    def __init__(self, *args):
        self.ticks = 0
        self.runs = 0
        self.behavior = "loop"
        self.lock = threading.Lock()
        self.entered = threading.Event()
        super().__init__(*args)

    def worker_duelist_kingdom(self, name, duel_times):
        with self.lock:
            self.runs += 1
        self.entered.set()
        if self.behavior == "error":
            raise ValueError("simulated worker failure")
        if self.behavior == "finish":
            return
        while True:
            checkpoint()
            with self.lock:
                self.ticks += 1
            sleep(0.02)


def main():
    original_stdout = sys.stdout
    states = []
    with tempfile.TemporaryDirectory() as temporary_directory:
        config_path = Path(temporary_directory) / "settings.ini"
        config = Config(str(config_path))
        config.duel_type = "duelist_kingdom"
        config.duel_times = 1
        root = tk.Tk()
        root.withdraw()
        gui = SmokeGUI(root, config, RuntimeContext())

        def pump_until(predicate, timeout=3):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                root.update()
                if predicate():
                    return
                time.sleep(0.005)
            raise AssertionError("Tk state transition timed out")

        def record(label):
            states.append({
                "step": label,
                "text": gui.start_button.cget("text"),
                "state": gui.start_button.cget("state"),
                "runs": gui.runs,
                "ticks": gui.ticks,
            })

        try:
            with mock.patch("gui.YugiohGUI.BaseDuel.prepare_task"), \
                    mock.patch("gui.YugiohGUI.send_feishu_alert") as alert, \
                    mock.patch("gui.YugiohGUI.messagebox.showerror") as showerror, \
                    mock.patch("gui.YugiohGUI.messagebox.showinfo"):
                root.update_idletasks()
                buttons = [widget for widget in gui.start_button.master.winfo_children()
                           if isinstance(widget, tk.Button)]
                assert len(buttons) == 3, len(buttons)
                assert gui.start_button.cget("text") == "开始"
                record("idle")
                gui.start_button.invoke()
                pump_until(lambda: gui.ticks >= 3)
                assert gui.start_button.cget("text") == "暂停"
                record("running")
                gui.start_button.invoke()
                assert gui.start_button.cget("text") == "继续"
                # Allow a step already past a checkpoint to settle, then verify freeze.
                time.sleep(0.05)
                paused_ticks = gui.ticks
                for _ in range(30):
                    root.update()
                    time.sleep(0.005)
                assert gui.ticks == paused_ticks
                record("paused")
                gui.start_button.invoke()
                pump_until(lambda: gui.ticks > paused_ticks)
                assert gui.runs == 1
                assert gui.start_button.cget("text") == "暂停"
                record("resumed_without_restart")
                gui.start_button.invoke()
                gui.stop_button.invoke()
                assert gui.start_button.cget("text") == "开始"
                assert gui.start_button.cget("state") == "disabled"
                pump_until(lambda: gui.duel_thread is None)
                assert gui.start_button.cget("state") == "normal"
                record("stopped_while_paused")

                for behavior in ("finish", "error"):
                    gui.behavior = behavior
                    old_runs = gui.runs
                    gui.start_button.invoke()
                    pump_until(lambda: gui.runs == old_runs + 1 and gui.duel_thread is None)
                    assert gui.start_button.cget("text") == "开始"
                    assert gui.start_button.cget("state") == "normal"
                    record(behavior)

                gui.duel_type.set("portal_duel")
                root.update_idletasks()
                def descendants(widget):
                    for child in widget.winfo_children():
                        yield child
                        yield from descendants(child)
                checkbox = next(widget for widget in descendants(gui.task_config_frame)
                                if isinstance(widget, tk.Checkbutton)
                                and "主页面" in widget.cget("text"))
                assert gui.portal_return_every_entry.cget("state") == "normal"
                gui.portal_return_every.set("3")
                assert gui._save_ui_settings()
                assert Config(str(config_path)).portal_duel_return_every == 3
                checkbox.invoke()
                assert not gui.portal_return_to_world.get()
                assert gui.portal_return_every_entry.cget("state") == "disabled"
                gui.portal_return_every.set("invalid")
                assert gui._save_ui_settings()
                assert Config(str(config_path)).portal_duel_return_every == 3
                checkbox.invoke()
                assert gui.portal_return_every_entry.cget("state") == "normal"
                assert not gui._save_ui_settings(show_validation_error=True)
                showerror.assert_called_once()
                gui.portal_return_every.set("3")
                assert gui._save_ui_settings()
                restored = Config(str(config_path))
                assert restored.portal_duel_return_to_world
                assert restored.portal_duel_return_every == 3
                alert.assert_not_called()
                states.append({"step": "portal_checkbox_validation_and_config_roundtrip", "every": 3})
        finally:
            gui._request_stop()
            if gui.duel_thread:
                gui.duel_thread.join(1)
            root.destroy()
            sys.stdout = original_stdout

    result = {"passed": True, "states": states, "live_game_actions": False}
    (TASK_DIR / "ui-controls-smoke.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
