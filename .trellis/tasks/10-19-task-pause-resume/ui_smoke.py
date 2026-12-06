"""Real GUI smoke harness: simulated progress only, no game input or webhook."""

import json
import os
from pathlib import Path
import sys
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
        self.smoke_ticks = 0
        self.smoke_runs = 0
        self.smoke_lock = threading.Lock()
        super().__init__(*args)

    def worker_duelist_kingdom(self, name, duel_times):
        with self.smoke_lock:
            self.smoke_runs += 1
        for _ in range(10000):
            checkpoint()
            with self.smoke_lock:
                self.smoke_ticks += 1
            sleep(0.2)


def main():
    config = Config(str(TASK_DIR / "ui-smoke-config.ini"))
    config.duel_type = "duelist_kingdom"
    config.duel_times = 1
    root = tk.Tk()
    root.withdraw()
    gui = SmokeGUI(root, config, RuntimeContext())
    history = []
    previous_state = None

    def report():
        nonlocal previous_state
        with gui.smoke_lock:
            ticks, runs = gui.smoke_ticks, gui.smoke_runs
        thread = gui.duel_thread
        label = str(gui.start_button.cget("text"))
        state = {
            "ticks": ticks,
            "runs": runs,
            "button_text": label,
            "button_state": str(gui.start_button.cget("state")),
            "worker_alive": bool(thread and thread.is_alive()),
            "observed_at": time.monotonic(),
            "log": gui.log_text.get("1.0", "end")[-1400:],
        }
        summary = (runs, label, state["button_state"], state["worker_alive"])
        if summary != previous_state:
            history.append({key: value for key, value in state.items() if key != "log"})
            previous_state = summary
        state["history"] = history
        output = TASK_DIR / "ui-state.json"
        temporary = output.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            temporary.replace(output)
        except PermissionError:
            pass
        root.title(f"暂停功能验证（模拟任务） | 进度 {ticks} | 启动次数 {runs}")
        if (TASK_DIR / "close-ui-smoke.marker").exists():
            if thread and thread.is_alive():
                gui.stop_duel()
            else:
                root.destroy()
                return
        root.after(100, report)

    root.after(100, report)
    root.after(300, root.deiconify)
    with mock.patch("gui.YugiohGUI.BaseDuel.prepare_task"), \
            mock.patch("gui.YugiohGUI.send_feishu_alert"):
        root.mainloop()


if __name__ == "__main__":
    main()
