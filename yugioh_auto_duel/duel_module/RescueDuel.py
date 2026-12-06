from util.TaskControl import checkpoint, sleep as task_sleep

from config.Config import Config
from config.RuntimeContext import RuntimeContext
from constant import CommonConstants, SpecialEventConstants, RescueDuelConstants
from duel_module.BaseDuel import BaseDuel
from util import ClickUtils, CommonUtils, DuelUtils, EventUtils
from util.RescueDuelEntry import (
    RescueEntryError, observe_rescue_activity, observe_rescue_page,
    select_rescue_entry, summon_own_boss, wait_for_rescue_entry,
    wait_for_matching_overlay, SETTLEMENT_CLEAN_POLLS,
    SettlementProgress, settle_rescue_results,
)


class RescueDuel(BaseDuel):
    def __init__(self, config: Config, runtime_context: RuntimeContext):
        super().__init__(config, runtime_context)
        self.summons_per_rescue = Config.parse_rescue_summons(
            getattr(config, "rescue_duel_summons_per_rescue", 1)
        )
        self.use_duel_disk = getattr(config, "rescue_duel_use_duel_disk", False) is True
        self.rotation_phase = "startup_owned"
        self.completed_summons = 0
        self.completed_duels = 0
        self._batch_boss_active = False
        # EventDispatcher uses .duel(), whose default entry/exit behavior is
        # retained. Only the dedicated panel's .work() enables rotation.
        self._rotation_enabled = False
        self._resume_matching_request = False
        self._settlement_progress = None

    def RescueDuel(self):
        pass

    def prepare(self):

        print("进入了救援决斗准备阶段")

        print("1. 检测图片: ", SpecialEventConstants.special_event_logo_dir + self.runtime_context.special_event_file_name)
        loc = ClickUtils.get_img_location(SpecialEventConstants.special_event_logo_dir + self.runtime_context.special_event_file_name)
        print("图片位置: ", loc)

        if loc is None:
            print("救援入口图片不在屏幕上，跳过救援决斗")
            self.runtime_context.special_event_file_name = None
            return

        while ClickUtils.get_img_location(SpecialEventConstants.special_event_logo_dir + self.runtime_context.special_event_file_name) is not None:
            ClickUtils.click_by_img(SpecialEventConstants.special_event_logo_dir + self.runtime_context.special_event_file_name)
            if ClickUtils.get_img_location(CommonConstants.close_button_img) is not None:
                ClickUtils.click_by_img(CommonConstants.close_button_img)
                task_sleep(1)
            CommonUtils.click_retry()

        task_sleep(3)

        while DuelUtils.get_hao_loc() is not None \
               or ClickUtils.get_img_location(CommonConstants.cancel_img) is not None:
            if ClickUtils.click_by_location(DuelUtils.get_hao_loc()):
                task_sleep(1.5)
            if ClickUtils.click_by_img(CommonConstants.cancel_img):
                task_sleep(1.5)

        select_rescue_entry(self, required=True)

        self.runtime_context.special_event_file_name = None

    def work(self):
        """Complete at most one battle; commit rotation only after settlement."""
        checkpoint()
        self._rotation_enabled = True
        self.runtime_context.duel_loc = None
        try:
            pending = bool(getattr(self.runtime_context, "rescue_matching_pending", False))
            self.runtime_context.rescue_matching_pending = False
            if not self.runtime_context.duel_success_flag:
                raise RescueEntryError("上一场救援决斗未成功，停止当前任务")
            pending = self._wait_for_entry_overlay() or pending
            if not pending:
                for attempt in range(6):
                    location = ClickUtils.get_img_location(RescueDuelConstants.event_img, raise_on_error=True)
                    if location is None:
                        break
                    if attempt == 5 or not ClickUtils.click_by_img(RescueDuelConstants.event_img):
                        raise RescueEntryError("无法进入救援活动，停止当前任务")
                    task_sleep(2)
                    CommonUtils.click_retry()
                pending = self._wait_for_entry_overlay()
            activity = None if pending else observe_rescue_activity(self)
            phase = self.rotation_phase
            if pending:
                phase = "rescue_only" if phase == "rescue_only" else "rescue"
                self._resume_matching_request = True
            elif activity.summon_unavailable:
                phase = self.rotation_phase = "rescue_only"
                self._batch_boss_active = False
                print("当前不满足副本召唤条件，本次运行持续救援决斗")
            elif phase == "startup_owned" and activity.upper is None:
                phase = "rescue"
            if phase not in ("rescue", "rescue_only"):
                if activity.upper is None:
                    print(f"救援轮换：召唤新副本 {self.completed_summons + 1}/{self.summons_per_rescue}")
                    if summon_own_boss(self) is None:
                        # Confirmed exhaustion or an unmet summon condition
                        # permits this run to remain in rescue.
                        phase = self.rotation_phase = "rescue_only"
                        self._batch_boss_active = False
                        print("当前无法召唤副本，本次运行改为持续救援决斗")
                    else:
                        self._batch_boss_active = True
                elif phase == "startup_owned":
                    print("救援轮换：先完成启动时已有的副本")
                if (phase != "rescue_only"
                        and not select_rescue_entry(self, required=True, summon_if_absent=False,
                                                    use_duel_disk=self.use_duel_disk)):
                    raise RescueEntryError("自己的副本入口在决斗前消失，停止当前任务")
            if phase in ("rescue", "rescue_only"):
                print("救援轮换：救援其他玩家一场；匹配中持续等待")
                if not pending:
                    if wait_for_rescue_entry(self):
                        self._resume_matching_request = True

            for stage in (self.before_duel, self.in_duel, self.after_duel):
                stage()
                if not self.runtime_context.duel_success_flag:
                    raise RescueEntryError("救援决斗未完成，轮换进度未计入")

            # Missing upper text alone never completes a boss. Settlement must
            # confirm either a summon control or the known unmet-condition page.
            activity = observe_rescue_activity(self, stable_polls=SETTLEMENT_CLEAN_POLLS)
            if activity.summon_unavailable:
                if phase == "owned_batch" and self._batch_boss_active:
                    self.completed_summons += 1
                self.rotation_phase = "rescue_only"
                self._batch_boss_active = False
            elif phase == "rescue":
                self.rotation_phase = "owned_batch"
                self.completed_summons = 0
                self._batch_boss_active = False
            elif phase != "rescue_only" and activity.summon is not None and activity.upper is None:
                if phase == "startup_owned":
                    self.rotation_phase = "rescue"
                elif self._batch_boss_active:
                    self.completed_summons += 1
                    self._batch_boss_active = False
                    if self.completed_summons >= self.summons_per_rescue:
                        self.rotation_phase = "rescue"
            self.completed_duels += 1
        except Exception:
            self.runtime_context.duel_success_flag = False
            raise

    def after_duel(self):
        if not self._rotation_enabled:
            return super().after_duel()
        self._settlement_progress = SettlementProgress()
        super().after_duel()
        if self.runtime_context.duel_success_flag:
            settle_rescue_results(self, self._settlement_progress, wait_for_completion=True)

    def _dismiss_post_duel_results(self):
        if self._rotation_enabled and self._settlement_progress is not None:
            settle_rescue_results(self, self._settlement_progress)
            return
        return super()._dismiss_post_duel_results()

    def _keep_post_duel_page(self):
        if not self._rotation_enabled:
            return False
        try:
            # BaseDuel calls this hook before its ordinary reward loop drains
            # late participant/chest/points results. Clear those first, even
            # when the underlying activity controls already match.
            self._dismiss_post_duel_results()
            activity = observe_rescue_page()
            if self._settlement_progress is not None:
                if activity.results or (activity.owner and not activity.blocked
                                        and not activity.rescue_progressed):
                    settle_rescue_results(self, self._settlement_progress, wait_for_completion=True)
                    return True
                return False
            if activity.results:
                observe_rescue_activity(self, stable_polls=SETTLEMENT_CLEAN_POLLS)
                return True
            if (not activity.owner or activity.blocked
                    or activity.rescue_progressed):
                return False
            activity = observe_rescue_activity(self, stable_polls=SETTLEMENT_CLEAN_POLLS)
            return activity.activity_state_known
        except Exception:
            self.runtime_context.duel_success_flag = False
            raise

    def _wait_for_entry_overlay(self):
        return wait_for_matching_overlay(self)

def prepare_clear_copy(self):
    select_rescue_entry(self, required=True)

def prepare_rescue_duel(self):
    if wait_for_rescue_entry(self):
        self._resume_matching_request = True
