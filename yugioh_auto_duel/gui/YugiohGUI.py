import sys
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, scrolledtext

import SkillUtils
from config.Config import Config
from config.RuntimeContext import RuntimeContext
from constant.CardJewelConvertConstants import DEFAULT_RARITY, VALID_RARITIES
from duel_module.BaseDuel import AppearancePopupError, BaseDuel, MapPageError
from duel_module.BingoGemFarm import BingoGemFarm
from duel_module.CardJewelConverter import CardJewelConverter
from duel_module.DuelDominationDuel import DuelDominationDuel
from duel_module.DuelistKingdomDuel import DuelistKingdomDuel
from duel_module.DuelistRoadDuel import DuelistRoadDuel
from duel_module.PasserDuelV2 import PasserDuelV2
from duel_module.PortalDuel import PortalDuel
from duel_module.RescueDuel import RescueDuel
from duel_module.TagDuelTournamentDuel import TagDuelTournamentDuel
from duel_module.WaveDuel import WaveDuel
from duel_module.RewardExtract import RewardExtract
from util.FeishuNotifier import send_feishu_alert
from util.TaskControl import (TaskCancelled, TaskControl, checkpoint, current_control,
                              sleep as task_sleep, task_scope, watchdog as create_watchdog)


PORTAL_DUEL_TIMEOUT_SECONDS = 5 * 60


class StdoutRedirector:
    def __init__(self, text_widget):
        self.text_widget = text_widget
        self._messages = queue.Queue(maxsize=10000)
        self._dropped = 0
        self._drop_lock = threading.Lock()
        self.text_widget.after(50, self._drain)

    def write(self, str):
        try:
            self._messages.put_nowait(str)
        except queue.Full:
            # Never block an automation worker behind a flooded GUI log.
            with self._drop_lock:
                self._dropped += 1

    def _drain(self):
        try:
            messages = []
            # Yield back to Tk even when a noisy worker keeps adding output.
            for _ in range(1000):
                try:
                    messages.append(self._messages.get_nowait())
                except queue.Empty:
                    break
            with self._drop_lock:
                dropped, self._dropped = self._dropped, 0
            if dropped:
                messages.append(f"\n日志过多，已略过 {dropped} 条输出\n")
            if messages:
                self.text_widget.insert(tk.END, "".join(messages))
                self.text_widget.see(tk.END)
            self.text_widget.after(50, self._drain)
        except tk.TclError:
            pass

    def flush(self):
        pass


class YugiohGUI:
    def __init__(self, master, config: Config, runtime_context: RuntimeContext):
        self.master = master
        self.master.title("Yugioh Bot - 决斗助手")

        # 设置窗口大小和居中显示
        window_width = 900
        window_height = 1080
        screen_width = self.master.winfo_screenwidth()
        screen_height = self.master.winfo_screenheight()

        # 计算窗口的居中位置
        position_top = int(screen_height / 2 - window_height / 2)
        position_left = int(screen_width / 2 - window_width / 2)
        self.master.geometry(f'{window_width}x{window_height}+{position_left}+{position_top}')

        # 决斗相关变量
        self.duel_type = tk.StringVar(value=config.duel_type)
        self.duel_times = tk.StringVar(value=str(config.duel_times))
        self.use_duel_orb = tk.BooleanVar(value=config.use_duel_orb)
        self.duel_orb_count = tk.StringVar(value=str(config.duel_orb_count))
        self.config = config
        self.runtime_context = runtime_context
        self.if_special_event_duel = tk.BooleanVar(value=self.config.if_special_event_duel)
        self.special_event_return_world_idx = tk.StringVar(
            value=str(self.config.special_event_duel_return_world_idx)
        )
        self.portal_return_world_idx = tk.StringVar(
            value=str(self.config.portal_duel_return_world_idx)
        )
        self.portal_return_to_world = tk.BooleanVar(
            value=self.config.portal_duel_return_to_world
        )
        self.portal_return_every = tk.StringVar(
            value=str(self.config.portal_duel_return_every)
        )
        self.duelist_road_switch_area = tk.BooleanVar(
            value=config.duelist_road_switch_area
        )
        self.duelist_road_laps_before_switch = tk.StringVar(
            value=str(config.duelist_road_laps_before_switch)
        )
        self.rescue_duel_summons_per_rescue = tk.StringVar(
            value=str(self.config.rescue_duel_summons_per_rescue)
        )
        self.rescue_duel_use_duel_disk = tk.BooleanVar(
            value=self.config.rescue_duel_use_duel_disk
        )
        self.portal_clean_passer_on_insufficient_items = tk.BooleanVar(
            value=self.config.portal_duel_clean_passer_on_insufficient_items
        )
        self.passer_return_world_idx = tk.StringVar(
            value=str(self.config.passer_duel_return_world_idx)
        )
        self.card_convert_rarity = tk.StringVar(
            value=getattr(self.config, "card_convert_rarity", DEFAULT_RARITY)
        )

        # 用于控制停止的标志
        self.stop_flag = False
        self.stop_event = threading.Event()
        self.duel_thread = None
        self.task_control = None

        self.create_widgets()
        self.master.protocol("WM_DELETE_WINDOW", self._on_close)

        # 重定向标准输出
        sys.stdout = StdoutRedirector(self.log_text)

    def create_widgets(self):
        # 功能选择区域
        options_frame = tk.LabelFrame(self.master, text="功能选择", padx=10, pady=10)
        options_frame.pack(fill="x", padx=10, pady=5)

        functions = [
            ("路人决斗", "passer_duel"),
            ("无限刷钻石", "bingo_gem_farm"),
            ("礼盒收钻石", "gift_box_gems"),
            ("传送门决斗", "portal_duel"),
            ("决斗者王国", "duelist_kingdom"),
            ("决斗者之路", "duelist_road"),
            ("决斗主宰", "duel_domination"),
            ("技能获取", "skill_get"),
            ("救援决斗", "rescue_duel"),
            ("波动决斗", "wave_duel"),
            ("组队决斗", "tag_duel"),
            ("奖励抽取", "reward_extract"),
            ("卡片转换", "card_convert"),
        ]

        # 每行显示3个功能
        for i, (text, value) in enumerate(functions):
            row = i // 3
            col = i % 3
            tk.Radiobutton(options_frame, text=text, variable=self.duel_type, value=value).grid(row=row, column=col, sticky="w", padx=10)

        self.duel_type.trace_add("write", lambda *args: self.update_task_config())

        # 功能配置区域
        self.task_config_frame = tk.LabelFrame(self.master, text="功能配置", padx=10, pady=10)
        self.task_config_frame.pack(fill="x", padx=10, pady=5)
        self.update_task_config()

        # 次数设置区域
        times_frame = tk.LabelFrame(self.master, text="运行次数设置", padx=10, pady=10)
        times_frame.pack(fill="x", padx=10, pady=5)

        tk.Label(times_frame, text="运行次数:").pack(side="left", padx=5)
        tk.Entry(times_frame, textvariable=self.duel_times, width=10).pack(side="left", padx=5)

        # 按钮区域
        button_frame = tk.Frame(self.master)
        button_frame.pack(pady=10)

        self.start_button = tk.Button(button_frame, text="开始", command=self.run_duel, width=15, bg="#4CAF50", fg="white")
        self.start_button.pack(side="left", padx=10)

        self.save_button = tk.Button(
            button_frame,
            text="保存配置",
            command=self.save_config,
            width=15,
            bg="#2196F3",
            fg="white",
        )
        self.save_button.pack(side="left", padx=10)

        self.stop_button = tk.Button(button_frame, text="停止", command=self.stop_duel, width=15, bg="#f44336", fg="white")
        self.stop_button.pack(side="left", padx=10)
        self._set_task_buttons(False)

        # 日志区域
        log_frame = tk.LabelFrame(self.master, text="日志面板", padx=10, pady=10)
        log_frame.pack(fill="both", expand=True, padx=10, pady=5)

        self.clear_log_button = tk.Button(
            log_frame, text="清除日志", command=self.clear_log, width=10
        )
        self.clear_log_button.pack(anchor="e", pady=(0, 5))

        self.log_text = scrolledtext.ScrolledText(log_frame, wrap=tk.WORD, height=15)
        self.log_text.pack(fill="both", expand=True)

    def clear_log(self):
        self.log_text.delete("1.0", tk.END)

    def update_task_config(self):
        # 清除现有控件
        for widget in self.task_config_frame.winfo_children():
            widget.destroy()

        duel_type = self.duel_type.get()
        if duel_type == "passer_duel":
            duel_orb_frame = tk.Frame(self.task_config_frame)
            duel_orb_frame.pack(anchor="w", pady=2)
            tk.Checkbutton(duel_orb_frame, text="使用决斗珠", variable=self.use_duel_orb).pack(side="left", padx=5)
            tk.Label(duel_orb_frame, text="使用次数:").pack(side="left", padx=5)
            tk.Entry(duel_orb_frame, textvariable=self.duel_orb_count, width=5).pack(side="left", padx=5)
            self._add_special_event_config(
                self.special_event_return_world_idx,
                "特殊事件结束返回世界:",
            )
            passer_return_frame = tk.Frame(self.task_config_frame)
            passer_return_frame.pack(anchor="w", pady=2)
            tk.Label(passer_return_frame, text="全部路人清理后返回世界:").pack(
                side="left", padx=5
            )
            tk.Entry(
                passer_return_frame,
                textvariable=self.passer_return_world_idx,
                width=5,
            ).pack(side="left", padx=5)
        elif duel_type == "gift_box_gems":
            tk.Label(self.task_config_frame, text="从末页向前检查，有宝石时收取该页所有奖励，最多领到 9999 钻。").pack(anchor="w")
        elif duel_type == "bingo_gem_farm":
            tk.Label(
                self.task_config_frame,
                text="请先手动切换到 VRAINS；每决斗一名路人领取一次 Bingo；无路人时使用决斗者宝珠，直到宝珠不可用或手动停止。",
                fg="gray", wraplength=820, justify="left",
            ).pack(anchor="w", padx=5, pady=2)
        elif duel_type == "portal_duel":
            return_frame = tk.Frame(self.task_config_frame)
            return_frame.pack(anchor="w", pady=2)
            tk.Checkbutton(
                return_frame,
                text="返回主页面，每决斗",
                variable=self.portal_return_to_world,
                command=self._update_portal_return_entry,
            ).pack(side="left", padx=5)
            self.portal_return_every_entry = tk.Entry(
                return_frame, textvariable=self.portal_return_every, width=5,
            )
            self.portal_return_every_entry.pack(side="left", padx=5)
            tk.Label(return_frame, text="次返回一次").pack(side="left", padx=5)
            self._update_portal_return_entry()
            self._add_special_event_config(
                self.portal_return_world_idx,
                "传送门决斗结束返回世界:",
            )
            tk.Label(
                self.task_config_frame, text="钥匙或活动物品不足时结束任务并通知飞书",
            ).pack(anchor="w", padx=5, pady=2)
        elif duel_type == "duelist_road":
            area_frame = tk.Frame(self.task_config_frame)
            area_frame.pack(anchor="w", pady=2)
            tk.Checkbutton(
                area_frame, text="自动切换区域", variable=self.duelist_road_switch_area,
                command=self._update_duelist_road_laps_entry,
            ).pack(side="left", padx=5)
            tk.Label(area_frame, text="当前区域完成").pack(side="left", padx=5)
            self.duelist_road_laps_entry = tk.Entry(
                area_frame, textvariable=self.duelist_road_laps_before_switch, width=5,
            )
            self.duelist_road_laps_entry.pack(side="left", padx=5)
            tk.Label(area_frame, text="圈后切换到下一区域").pack(side="left", padx=5)
            self._update_duelist_road_laps_entry()
        elif duel_type == "rescue_duel":
            rescue_frame = tk.Frame(self.task_config_frame)
            rescue_frame.pack(anchor="w", pady=2)
            tk.Label(rescue_frame, text="每救援1场前召唤副本次数:").pack(
                side="left", padx=5
            )
            self.rescue_summons_entry = tk.Entry(
                rescue_frame, textvariable=self.rescue_duel_summons_per_rescue, width=5
            )
            self.rescue_summons_entry.pack(side="left", padx=5)
            self.rescue_duel_disk_checkbox = tk.Checkbutton(
                self.task_config_frame,
                text="高级副本使用决斗盘",
                variable=self.rescue_duel_use_duel_disk,
            )
            self.rescue_duel_disk_checkbox.pack(anchor="w", padx=5, pady=2)
            tk.Label(
                self.task_config_frame,
                text="勾选后，决斗盘可用时自动使用；不可用时进入普通副本。修改在下次启动任务时生效。",
                fg="gray", wraplength=820, justify="left",
            ).pack(anchor="w", padx=5, pady=2)
            tk.Label(
                self.task_config_frame,
                text="启动先完成已有副本，再救援1场；之后按设定次数召唤副本并救援1场循环。"
                     "普通召唤物品不足时改用高等级召唤；物品都不足或不满足召唤条件时持续救援，匹配中持续等待。",
                fg="gray", wraplength=820, justify="left",
            ).pack(anchor="w", padx=5, pady=2)
        elif duel_type == "card_convert":
            tk.Label(
                self.task_config_frame,
                text="请先打开目标卡片详情页；游戏窗口需为 1099×648 且完整可见",
                fg="gray",
            ).pack(anchor="w", padx=5, pady=2)
            tk.Label(
                self.task_config_frame,
                text="固定 1 批：下滚 5 次 → 点击 30 个位置 → 点击转换后停止",
                fg="gray",
            ).pack(anchor="w", padx=5, pady=2)
        else:
            tk.Label(self.task_config_frame, text="该任务暂无额外配置", fg="gray").pack()

    def _update_portal_return_entry(self):
        self.portal_return_every_entry.configure(
            state="normal" if self.portal_return_to_world.get() else "disabled"
        )

    def _sync_portal_return_config(self, show_validation_error=True):
        enabled = self.portal_return_to_world.get()
        # Disabled input may contain an unfinished edit; keep the last valid value.
        if enabled:
            try:
                interval = int(self.portal_return_every.get())
                if interval <= 0:
                    raise ValueError
            except ValueError:
                if show_validation_error:
                    messagebox.showerror("错误", "传送门返回主页面次数必须是大于 0 的整数")
                return False
            self.config.portal_duel_return_every = interval
        self.config.portal_duel_return_to_world = enabled
        return True

    def _add_special_event_config(self, return_world_idx, return_world_label):
        special_event_frame = tk.Frame(self.task_config_frame)
        special_event_frame.pack(anchor="w", pady=2)
        tk.Checkbutton(
            special_event_frame,
            text="处理特殊决斗事件",
            variable=self.if_special_event_duel,
        ).pack(side="left", padx=5)
        tk.Label(special_event_frame, text=return_world_label).pack(side="left", padx=5)
        tk.Entry(special_event_frame, textvariable=return_world_idx, width=5).pack(side="left", padx=5)

    def _update_duelist_road_laps_entry(self):
        self.duelist_road_laps_entry.configure(
            state="normal" if self.duelist_road_switch_area.get() else "disabled"
        )

    def _sync_duelist_road_config(self, show_validation_error=True):
        enabled = self.duelist_road_switch_area.get()
        if enabled:
            try:
                self.config.duelist_road_laps_before_switch = Config.parse_duelist_road_laps(
                    self.duelist_road_laps_before_switch.get()
                )
            except ValueError as exc:
                if show_validation_error:
                    messagebox.showerror("错误", str(exc))
                return False
        self.config.duelist_road_switch_area = enabled
        return True

    def _sync_rescue_config(self, show_validation_error=True):
        try:
            summons = Config.parse_rescue_summons(
                self.rescue_duel_summons_per_rescue.get()
            )
        except ValueError:
            if show_validation_error:
                messagebox.showerror("错误", "救援前召唤副本次数必须是大于 0 的整数")
            return False
        self.config.rescue_duel_summons_per_rescue = summons
        self.config.rescue_duel_use_duel_disk = self.rescue_duel_use_duel_disk.get()
        return True

    def _sync_special_event_config(self, return_world_idx, config_attr):
        if not self._sync_return_world_idx(return_world_idx, config_attr):
            return False

        self.config.if_special_event_duel = self.if_special_event_duel.get()
        self.config.portal_duel_clean_passer_on_insufficient_items = (
            self.portal_clean_passer_on_insufficient_items.get()
        )
        return True

    def _sync_return_world_idx(self, return_world_idx, config_attr):
        try:
            world_idx = int(return_world_idx.get())
            if world_idx <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("错误", "事件结束返回世界必须是大于 0 的整数")
            return False

        setattr(self.config, config_attr, world_idx)
        return True

    def _save_ui_settings(self, show_validation_error=False):
        """Persist UI values without starting a task."""
        if not self._sync_portal_return_config(show_validation_error):
            return False
        if not self._sync_rescue_config(show_validation_error):
            return False
        if not self._sync_duelist_road_config(show_validation_error):
            return False
        self.config.duel_type = self.duel_type.get()
        self.config.use_duel_orb = self.use_duel_orb.get()
        self.config.if_special_event_duel = self.if_special_event_duel.get()
        self.config.portal_duel_clean_passer_on_insufficient_items = (
            self.portal_clean_passer_on_insufficient_items.get()
        )
        rarity = self.card_convert_rarity.get().upper()
        self.config.card_convert_rarity = (
            rarity if rarity in VALID_RARITIES else DEFAULT_RARITY
        )

        for variable, config_attr, minimum in (
            (self.duel_times, "duel_times", 1),
            (self.duel_orb_count, "duel_orb_count", 0),
            (self.special_event_return_world_idx, "special_event_duel_return_world_idx", 1),
            (self.portal_return_world_idx, "portal_duel_return_world_idx", 1),
            (self.passer_return_world_idx, "passer_duel_return_world_idx", 1),
        ):
            try:
                value = int(variable.get())
                if value >= minimum:
                    setattr(self.config, config_attr, value)
                else:
                    raise ValueError
            except ValueError:
                if show_validation_error:
                    messagebox.showerror("错误", "请填写有效的配置数值")
                return False

        self.config.save()
        return True

    def save_config(self):
        if self._save_ui_settings(show_validation_error=True):
            messagebox.showinfo("提示", "配置已保存")

    def _on_close(self):
        self._request_stop()
        self._save_ui_settings()
        self.master.destroy()

    def run_duel(self):
        if self.duel_thread and self.duel_thread.is_alive():
            self.toggle_pause()
            return

        duel_type = self.duel_type.get()

        # 验证并同步当前功能的页面配置
        if duel_type == "passer_duel" and self.use_duel_orb.get():
            try:
                orb_count = int(self.duel_orb_count.get())
                if orb_count < 0:
                    messagebox.showerror("错误", "决斗珠使用次数不能小于0")
                    return
                # 将配置同步到 config 对象
                self.config.use_duel_orb = True
                self.config.duel_orb_count = orb_count
            except ValueError:
                messagebox.showerror("错误", "决斗珠使用次数必须是整数")
                return
        else:
            self.config.use_duel_orb = False
            self.config.duel_orb_count = 0

        if duel_type == "passer_duel":
            if not self._sync_special_event_config(
                self.special_event_return_world_idx,
                "special_event_duel_return_world_idx",
            ):
                return
            if not self._sync_return_world_idx(
                self.passer_return_world_idx,
                "passer_duel_return_world_idx",
            ):
                return
        elif duel_type == "portal_duel":
            if not self._sync_portal_return_config():
                return
            if not self._sync_special_event_config(
                self.portal_return_world_idx,
                "portal_duel_return_world_idx",
            ):
                return
        elif duel_type == "rescue_duel":
            if not self._sync_rescue_config():
                return
        elif duel_type == "duelist_road":
            if not self._sync_duelist_road_config():
                return

        # 验证运行次数输入
        try:
            duel_times = int(self.duel_times.get())
            if duel_times <= 0:
                messagebox.showerror("错误", "运行次数必须大于0")
                return
        except ValueError:
            messagebox.showerror("错误", "运行次数必须是整数")
            return

        if duel_type in ("card_convert", "bingo_gem_farm", "gift_box_gems"):
            if duel_times != 1:
                print("该功能自行控制循环，运行次数已调整为 1")
            duel_times = 1
            self.duel_times.set("1")

        self.config.duel_type = duel_type
        self.config.duel_times = duel_times
        self.config.save()

        self.stop_flag = False
        self.stop_event = threading.Event()
        self.task_control = TaskControl(self.stop_event)
        # 获取功能名称用于显示
        func_name = ""
        for text, val in [
            ("路人决斗", "passer_duel"),
            ("无限刷钻石", "bingo_gem_farm"),
            ("礼盒收钻石", "gift_box_gems"),
            ("传送门决斗", "portal_duel"),
            ("决斗者王国", "duelist_kingdom"),
            ("决斗者之路", "duelist_road"),
            ("决斗主宰", "duel_domination"),
            ("技能获取", "skill_get"),
            ("救援决斗", "rescue_duel"),
            ("波动决斗", "wave_duel"),
            ("组队决斗", "tag_duel"),
            ("奖励抽取", "reward_extract"),
            ("卡片转换", "card_convert"),
        ]:
            if val == duel_type:
                func_name = text
                break

        print(f"--- {func_name} 功能启动 (共运行 {duel_times} 次) ---")

        target_func = None
        if duel_type == "passer_duel":
            target_func = self.worker_passer_duel
        elif duel_type == "gift_box_gems":
            target_func = self.worker_gift_box_gems
        elif duel_type == "bingo_gem_farm":
            target_func = self.worker_bingo_gem_farm
        elif duel_type == "portal_duel":
            target_func = self.worker_portal_duel
        elif duel_type == "duelist_kingdom":
            target_func = self.worker_duelist_kingdom
        elif duel_type == "duelist_road":
            target_func = self.worker_duelist_road
        elif duel_type == "duel_domination":
            target_func = self.worker_duel_domination
        elif duel_type == "skill_get":
            target_func = self.worker_skill_get
        elif duel_type == "rescue_duel":
            target_func = self.worker_rescue_duel
        elif duel_type == "wave_duel":
            target_func = self.worker_wave_duel
        elif duel_type == "tag_duel":
            target_func = self.worker_tag_duel
        elif duel_type == "reward_extract":
            target_func = self.worker_reward_extract
        elif duel_type == "card_convert":
            target_func = self.worker_card_convert

        if target_func:
            self.duel_thread = threading.Thread(
                target=self._run_worker,
                args=(target_func, func_name, duel_times, self.task_control),
            )
            self.duel_thread.daemon = True
            self._set_task_buttons(True)
            self.duel_thread.start()
            self._wait_for_thread_stop(self.duel_thread)

    def _run_worker(self, target_func, func_name, duel_times, control=None):
        control = control or TaskControl(self.stop_event)
        with task_scope(control):
            try:
                checkpoint()
                BaseDuel(self.config, self.runtime_context).prepare_task()
                checkpoint()
                target_func(func_name, duel_times)
            except TaskCancelled:
                print(f"--- {func_name} 已立即停止 ---")
            except Exception as exc:
                # Watchdog cancellation already owns its terminal alert. Also
                # keep errors caused by a user's stop request quiet.
                already_stopping = self.stop_event.is_set()
                self.stop_flag = True
                control.stop()
                print(f"--- {func_name} 异常停止：{type(exc).__name__}: {exc} ---")
                if isinstance(exc, MapPageError):
                    condition = "HOME / WORLD 页面流程异常，任务已停止"
                else:
                    condition = "任务执行异常，任务已停止"
                if (isinstance(exc, MapPageError) or func_name == "传送门决斗") and not already_stopping:
                    occurred_at = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
                    message = (
                        f"任务类型：{func_name}\n"
                        f"异常条件：{condition}\n"
                        f"停止原因：{exc}\n"
                        + (f"异常类型：{type(exc).__name__}\n" if func_name == "传送门决斗" else "")
                        + f"发生时间：{occurred_at}"
                    )
                    send_feishu_alert(
                        message,
                        getattr(self.config, 'yugioh_auto_duel_feishu_webhook_url', ''),
                    )
            finally:
                control.finish()

    def worker_passer_duel(self, name, duel_times):
        passer_duel = PasserDuelV2(self.config, self.runtime_context)
        for i in range(duel_times):
            if self.stop_flag: break
            checkpoint()
            print(f"准备运行第 {i+1} 次 {name}")
            if self._run_passer_cleanup_with_watchdog(passer_duel, name, i + 1):
                break
            print(f"第 {i+1} 次 {name} 结束, 时间: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())}")
            if i + 1 == duel_times:
                break
            for _ in range(120): # sleep 120s but check stop_flag
                if self.stop_flag: break
                checkpoint()
                task_sleep(1)
        print(f"--- {name} 已停止 ---")

    def worker_gift_box_gems(self, name, duel_times):
        from duel_module.GiftBoxGems import GiftBoxGems
        GiftBoxGems().run()

    def worker_bingo_gem_farm(self, name, duel_times):
        checkpoint()
        BingoGemFarm(self.config, self.runtime_context).run()
        print(f"--- {name} 已停止 ---")

    def _run_passer_cleanup_with_watchdog(self, passer_duel, source_name, run_number):
        """执行一次带分轮监控的路人清理，返回是否超时。"""
        completed_event = threading.Event()
        timeout_event = threading.Event()
        state_lock = threading.Lock()
        timeout_seconds = (
            self.config.passer_duel_first_run_timeout_minutes
            if run_number == 1
            else self.config.passer_duel_subsequent_run_timeout_minutes
        ) * 60
        watchdog = create_watchdog(
            timeout_seconds,
            self._handle_passer_duel_timeout,
            args=(
                source_name,
                run_number,
                timeout_seconds,
                completed_event,
                timeout_event,
                state_lock,
            ),
            claim_callback=True,
        )
        watchdog.daemon = True
        watchdog.start()
        try:
            passer_duel.run()
        finally:
            # 与超时回调共用同一把锁，避免任务已返回时误报。
            with state_lock:
                completed_event.set()
            watchdog.cancel()

        return timeout_event.is_set()

    def _handle_passer_duel_timeout(
        self,
        source_name,
        run_number,
        timeout_seconds,
        completed_event,
        timeout_event,
        state_lock,
        *,
        _claim_only=False,
    ):
        """路人清理单次任务超时后告警，并请求协作式停止工作线程。"""
        with state_lock:
            if completed_event.is_set() or timeout_event.is_set() or self.stop_event.is_set():
                return
            timeout_event.set()

        self._request_stop()
        def notify():
            occurred_at = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
            timeout_minutes = timeout_seconds // 60
            print(f"第 {run_number} 次 {source_name} 超过 {timeout_minutes} 分钟，已请求停止")
            message = (
                "任务类型：清理路人\n"
                f"任务来源：{source_name}\n"
                f"异常条件：第 {run_number} 次任务执行超过 {timeout_minutes} 分钟仍未结束\n"
                f"超时阈值：{timeout_seconds} 秒\n"
                f"发生时间：{occurred_at}"
            )
            send_feishu_alert(
                message,
                getattr(self.config, 'yugioh_auto_duel_feishu_webhook_url', ''),
            )

        if _claim_only:
            return notify
        notify()

    def worker_portal_duel(self, name, duel_times):
        portal_duel = PortalDuel(self.config, self.runtime_context)
        for i in range(duel_times):
            if self.stop_flag: break
            checkpoint()
            print(f"准备运行第 {i+1} 次 {name}")
            completed_event = threading.Event()
            timeout_event = threading.Event()
            state_lock = threading.Lock()
            watchdog = create_watchdog(
                PORTAL_DUEL_TIMEOUT_SECONDS,
                self._handle_portal_duel_timeout,
                args=(name, i + 1, completed_event, timeout_event, state_lock),
                claim_callback=True,
            )
            watchdog.daemon = True
            watchdog.start()
            try:
                portal_duel.duel()
            finally:
                # 与超时回调共用同一把锁，避免任务已返回时误报。
                with state_lock:
                    completed_event.set()
                watchdog.cancel()

            if timeout_event.is_set():
                break
            if portal_duel.insufficient_items:
                self._request_stop()
                print("传送门钥匙或活动物品数量不足，当前任务已结束")
                occurred_at = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
                send_feishu_alert(
                    "任务类型：传送门决斗\n"
                    f"任务名称：{name}\n"
                    "结束原因：钥匙或活动物品数量不足（物品数量不足）\n"
                    f"检测轮次：第 {i + 1} 次\n"
                    "处理结果：已结束当前任务\n"
                    f"发生时间：{occurred_at}",
                    getattr(self.config, 'yugioh_auto_duel_feishu_webhook_url', ''),
                )
                break
            if getattr(self.runtime_context, "duel_success_flag", True) is False:
                raise RuntimeError(f"第 {i + 1} 次传送门决斗流程未成功完成，停止后续轮次")
            print(f"第 {i+1} 次 {name} 结束")
        print(f"--- {name} 已停止 ---")

    def _handle_portal_duel_timeout(
        self,
        name,
        run_number,
        completed_event,
        timeout_event,
        state_lock,
        *,
        _claim_only=False,
    ):
        """传送门单次任务超时后告警，并请求协作式停止工作线程。"""
        with state_lock:
            if completed_event.is_set() or timeout_event.is_set() or self.stop_event.is_set():
                return
            timeout_event.set()
        self._request_stop()
        def notify():
            occurred_at = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
            timeout_minutes = PORTAL_DUEL_TIMEOUT_SECONDS // 60
            print(f"第 {run_number} 次 {name} 超过 {timeout_minutes} 分钟，已请求停止")
            message = (
                "任务类型：传送门决斗\n"
                f"异常条件：第 {run_number} 次任务执行超过 {timeout_minutes} 分钟仍未结束\n"
                f"超时阈值：{PORTAL_DUEL_TIMEOUT_SECONDS} 秒\n"
                f"发生时间：{occurred_at}"
            )
            send_feishu_alert(
                message,
                getattr(self.config, 'yugioh_auto_duel_feishu_webhook_url', ''),
            )

        if _claim_only:
            return notify
        notify()

    def worker_duelist_kingdom(self, name, duel_times):
        duelist_kingdom_duel = DuelistKingdomDuel(self.config, self.runtime_context)
        for i in range(duel_times):
            if self.stop_flag: break
            checkpoint()
            print(f"准备运行第 {i+1} 次 {name}")
            duelist_kingdom_duel.duel()
            print(f"第 {i+1} 次 {name} 结束")
        print(f"--- {name} 已停止 ---")

    def worker_duelist_road(self, name, duel_times):
        duelist_road_duel = DuelistRoadDuel(self.config, self.runtime_context)
        for i in range(duel_times):
            if self.stop_flag: break
            checkpoint()
            print(f"准备运行第 {i+1} 次 {name}")
            duelist_road_duel.duel()
            if duelist_road_duel.insufficient_keys:
                break
            print(f"第 {i+1} 次 {name} 结束")
        print(f"--- {name} 已停止 ---")

    def worker_duel_domination(self, name, duel_times):
        duel_domination = DuelDominationDuel(self.config, self.runtime_context)
        for i in range(duel_times):
            if self.stop_flag: break
            checkpoint()
            print(f"准备运行第 {i+1} 次 {name}")
            duel_domination.duel()
            print(f"第 {i+1} 次 {name} 结束")
        print(f"--- {name} 已停止 ---")

    def worker_skill_get(self, name, duel_times):
        for i in range(duel_times):
            if self.stop_flag: break
            checkpoint()
            print(f"准备运行第 {i+1} 次 {name}")
            SkillUtils.get_skill()
            print(f"第 {i+1} 次 {name} 结束")
        print(f"--- {name} 已停止 ---")

    def worker_rescue_duel(self, name, duel_times):
        rescue_duel = RescueDuel(self.config, self.runtime_context)
        for i in range(duel_times):
            if self.stop_flag: break
            checkpoint()
            print(f"准备运行第 {i+1} 次 {name}")
            rescue_duel.work()
            print(f"第 {i+1} 次 {name} 结束")
        print(f"--- {name} 已停止 ---")

    def worker_wave_duel(self, name, duel_times):
        wave_duel = WaveDuel(self.config, self.runtime_context)
        for i in range(duel_times):
            if self.stop_flag: break
            checkpoint()
            print(f"准备运行第 {i+1} 次 {name}")
            wave_duel.duel()
            print(f"第 {i+1} 次 {name} 结束")
        print(f"--- {name} 已停止 ---")

    def worker_tag_duel(self, name, duel_times):
        tag_duel = TagDuelTournamentDuel(self.config, self.runtime_context)
        for i in range(duel_times):
            if self.stop_flag: break
            checkpoint()
            print(f"准备运行第 {i+1} 次 {name}")
            tag_duel.duel()
            print(f"第 {i+1} 次 {name} 结束")
            task_sleep(3)
        print(f"--- {name} 已停止 ---")

    def worker_reward_extract(self, name, duel_times):
        reward_extract = RewardExtract(self.config, self.runtime_context)
        for i in range(duel_times):
            if self.stop_flag: break
            checkpoint()
            print(f"准备运行第 {i+1} 次 {name}")
            if reward_extract.extractLotteryReward():
                print(f"第 {i+1} 次 {name} 结束")
            if reward_extract.insufficient_coins:
                print("彩票硬币不足，奖励抽取正常结束")
                break
            task_sleep(0.5)
        print(f"--- {name} 已停止 ---")

    def worker_card_convert(self, name, duel_times):
        if duel_times != 1:
            print("[卡片转换] 固定执行 1 批，忽略额外运行次数；点击转换后停止")
        converter = CardJewelConverter(logger=print)
        result = converter.run_selection(self.stop_event)
        if result.submitted:
            print(f"--- {name} 已提交选择：点击 30 个位置并点击转换；未验证转换结果 ---")
        else:
            print(
                f"--- {name} 已停止：已点击 {result.clicked_copies}/30 个位置；"
                f"原因：{result.stopped_reason} ---"
            )

    def _set_task_buttons(self, running):
        # Called only by Tk callbacks, never by the automation thread.
        self.start_button.configure(text="暂停" if running else "开始", state="normal")
        self.stop_button.configure(state="normal" if running else "disabled")

    def toggle_pause(self):
        control = self.task_control
        if control is None or self.duel_thread is None or not self.duel_thread.is_alive():
            return
        if control.paused:
            if control.resume():
                self.start_button.configure(text="暂停")
                print("当前功能已继续")
        elif control.pause():
            self.start_button.configure(text="继续")
            print("当前功能已暂停")

    def _request_stop(self):
        self.stop_flag = True
        control = getattr(self, "task_control", None) or current_control()
        if control is not None:
            control.stop()
        else:
            self.stop_event.set()

    def stop_duel(self):
        if self.duel_thread and self.duel_thread.is_alive():
            self._request_stop()
            self.start_button.configure(text="开始", state="disabled")
            self.stop_button.configure(state="disabled")
            print("已请求立即停止当前功能")
        else:
            messagebox.showinfo("警告", "没有进行中的功能")

    def _wait_for_thread_stop(self, thread):
        if self.duel_thread is not thread:
            return
        if thread.is_alive():
            if self.stop_event.is_set():
                self.start_button.configure(text="开始", state="disabled")
                self.stop_button.configure(state="disabled")
            self.master.after(50, lambda: self._wait_for_thread_stop(thread))
            return
        self.duel_thread = None
        self.task_control = None
        self._set_task_buttons(False)
        print("当前功能已结束，可以开始其他功能")
