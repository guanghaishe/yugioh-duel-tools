"""Repeat VRAINS passer duels and claim Bingo rewards after each duel."""

from duel_module.BaseDuel import MapPageError
from duel_module.BingoReward import BingoReward
from duel_module.PasserDuelV2 import PasserDuelV2
from util import ClickUtils
from util.TaskControl import checkpoint, sleep as task_sleep


class BingoGemFarm(PasserDuelV2):
    def run(self):
        bingo = BingoReward(self.config, self.runtime_context)
        duels = 0
        orbs = 0
        orb_claims_remaining = 0
        while True:
            checkpoint()
            passer_loc = self.get_passer_loc(map_confirmed=True)
            if passer_loc is None:
                print("VRAINS 当前没有路人，尝试使用决斗者宝珠")
                if not self.use_duel_orb():
                    print("决斗者宝珠不可用，刷钻石任务结束")
                    break
                orbs += 1
                orb_claims_remaining = 2
                task_sleep(2)
                # Allow the map to repopulate before concluding the orb failed.
                for _ in range(3):
                    checkpoint()
                    if self.get_passer_loc(map_confirmed=True) is not None:
                        break
                    task_sleep(2)
                else:
                    print("使用宝珠后仍无路人，刷钻石任务结束")
                    break
                continue

            if not ClickUtils.click_by_location(passer_loc):
                raise MapPageError("点击 VRAINS 路人失败，刷钻石任务停止")
            self.duel()
            if self.runtime_context.duel_success_flag is False:
                raise MapPageError("VRAINS 路人决斗未完成，停止领取 Bingo 奖励")
            duels += 1
            print(f"VRAINS 第 {duels} 次路人决斗完成，领取 Bingo 宝箱")
            bingo.claim(include_orb=orb_claims_remaining > 0)
            if orb_claims_remaining > 0:
                orb_claims_remaining -= 1
        print(f"刷钻石结束：完成 {duels} 次决斗，使用 {orbs} 个决斗者宝珠")
