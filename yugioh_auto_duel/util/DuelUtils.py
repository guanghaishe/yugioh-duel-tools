from util.TaskControl import sleep as task_sleep, checkpoint
from util.TimeFormat import format_elapsed
import os
import time

from pyautogui import Point

from constant import DuelConstants, CommonConstants, SpecialEventConstants
from util import ClickUtils, CommonUtils, MapPageDetector
from constant.YuGiOhSeries import YuGiOhSeries

duel_logo_list = []
reward_logo_list = []
end_reward_logo_list = []
activity_logo_list = []
hao_logo_list = []


def _duel_logo_paths():
    if not duel_logo_list:
        duel_logo_list.extend(sorted(os.listdir(DuelConstants.duel_logo_dir)))
    return [DuelConstants.duel_logo_dir + filename for filename in duel_logo_list]


def get_duel_logo_loc():
    return ClickUtils.get_first_img_location(_duel_logo_paths(), ignore_errors=True, log_timing=False)


def get_all_duel_logo_locs():
    return ClickUtils.get_all_img_locations(_duel_logo_paths())


def get_event_level_loc():
    if ClickUtils.get_img_location(SpecialEventConstants.level_60_img, 0.9) is not None:
        return ClickUtils.get_img_location(SpecialEventConstants.level_60_img, 0.9)

    if ClickUtils.get_img_location(SpecialEventConstants.level_40_img) is not None:
        return ClickUtils.get_img_location(SpecialEventConstants.level_40_img)

    return None

def if_exist_reward() -> bool:
    """
    判断是否存在奖励图标
    :return: 存在返回True, 不存在返回False
    """
    global reward_logo_list
    if not reward_logo_list or len(reward_logo_list) == 0:
        for filename in os.listdir(CommonConstants.reward_logo_dir):
            reward_logo_list.append(filename)

    paths = [CommonConstants.reward_logo_dir + filename for filename in reward_logo_list]
    return ClickUtils.get_first_img_location(paths, ignore_errors=True, log_timing=False) is not None


def if_exist_end_reward() -> bool:
    """
    判断是否存在奖励领取结束页面
    :return: 存在返回True, 不存在返回False
    """
    global end_reward_logo_list
    if not end_reward_logo_list or len(end_reward_logo_list) == 0:
        for filename in os.listdir(CommonConstants.end_reward_logo_dir):
            end_reward_logo_list.append(filename)

    paths = [CommonConstants.end_reward_logo_dir + filename for filename in end_reward_logo_list]
    return ClickUtils.get_first_img_location(paths, ignore_errors=True, log_timing=False) is not None


WORLD_CHANGE_MAX_ATTEMPTS = 4
WORLD_CHANGE_NETWORK_MAX_ATTEMPTS = 15


def change_world(world_idx):
    """Return True only after the target's selected menu row and closed map are observed."""
    started = time.monotonic()
    name = YuGiOhSeries.get_name_by_number(world_idx)
    if type(world_idx) is not int or name is None:
        print(f"切换世界失败：无效世界编号 {world_idx!r}")
        return False
    label = f"{world_idx}（{name}）"
    path = CommonUtils.build_img_path(f"{world_idx:02}", DuelConstants.world_logo_dir)
    print(f"准备返回世界 {label}，模板：{path}")
    phase = "打开菜单"
    attempts = 0
    network_attempts = 0
    menu_requested = False
    menu_point = None
    target_clicked = False
    verified = False
    last_state = "未知"

    def fail(reason):
        print(f"返回世界 {label} 失败：{reason}；阶段={phase}，最后页面={last_state}；[耗时] 总计 {format_elapsed(time.monotonic() - started)}")
        return False

    try:
        while attempts < WORLD_CHANGE_MAX_ATTEMPTS:
            checkpoint()
            print(f"返回世界 {label}：{phase}，检查 {attempts + 1}/{WORLD_CHANGE_MAX_ATTEMPTS}")
            observed_at = time.monotonic()
            observation = MapPageDetector.read_world_selection(target_world_id=world_idx)
            print(f"[耗时] 返回世界 {label}：{phase} 第 {attempts + 1} 次识别 {format_elapsed(time.monotonic() - observed_at)}", flush=True)
            page = observation.page
            last_state = page.summary
            print(f"返回世界页面识别：{last_state}")
            if page.overlay == "network_retry":
                if network_attempts >= WORLD_CHANGE_NETWORK_MAX_ATTEMPTS:
                    return fail("网络重试次数耗尽")
                network_attempts += 1
                print(f"返回世界遇到网络弹窗，点击重试（{network_attempts}/{WORLD_CHANGE_NETWORK_MAX_ATTEMPTS}）")
                if page.overlay_action is None or not ClickUtils.click_by_location(page.overlay_action):
                    return fail("网络重试按钮缺失或点击失败")
                attempts = 0
                menu_requested = False
                menu_point = None
                verified = False
                task_sleep(3)
                continue
            if page.overlay == "world_selector":
                found = []
                for series in YuGiOhSeries.series_list:
                    match = observation.worlds.get(series.value)
                    found.append(f"{series.value}({series.name})=" +
                                 (f"{match.score:.3f}" if match is not None else "未找到"))
                print("世界图标核对：" + "，".join(found))
                if verified:
                    # A submitted toggle click is not proof that the menu closed.
                    attempts += 1
                elif observation.selected_world == world_idx:
                    print(f"已确认当前世界为 {label}，收起菜单后再次确认地图")
                    # The same bottom control toggles the selector. Esc does
                    # not close this menu in the game.
                    close_point = page.world_menu or menu_point
                    if close_point is None:
                        return fail("缺少世界菜单按钮坐标，无法确认关闭")
                    if not ClickUtils.click_by_location(close_point):
                        return fail("关闭已验证的世界菜单失败")
                    verified = True
                    phase, attempts = "确认菜单已关闭", 0
                elif target_clicked:
                    print(f"尚未确认返回世界 {label}：当前选中={observation.selected_world}，等待切换完成")
                    attempts += 1
                else:
                    match = observation.worlds.get(world_idx)
                    if match is None:
                        print(f"未能找到值为 {world_idx} 的图标（{name}），模板={path}，本次不点击，等待重试")
                        attempts += 1
                    else:
                        print(f"找到目标世界 {label}，匹配={match.score:.3f}，坐标={match.point}")
                        if not ClickUtils.click_by_location(match.point):
                            return fail("目标世界点击失败")
                        target_clicked = True
                        menu_requested = False
                        phase, attempts = "验证目标世界", 0
            elif page.overlay is None and page.mode in ("home", "world"):
                if verified:
                    print(f"已成功返回世界 {label}，菜单已关闭，地图={page.mode.upper()}")
                    print(f"[耗时] 返回世界 {label} 总计：{format_elapsed(time.monotonic() - started)}", flush=True)
                    return True
                if not menu_requested:
                    if page.world_menu is None:
                        print(f"返回世界 {label}：未找到当前地图的世界菜单入口，等待重试")
                        attempts += 1
                    else:
                        if not ClickUtils.click_by_location(page.world_menu):
                            return fail("打开世界选择菜单失败")
                        menu_point = page.world_menu
                        menu_requested = True
                        phase, attempts = "确认世界选择菜单", 0
                else:
                    print(f"返回世界 {label}：菜单尚未打开，等待重试")
                    attempts += 1
            else:
                print(f"返回世界 {label}：当前页面未就绪或被弹窗遮挡，等待重试")
                attempts += 1
            task_sleep(1)
    except Exception as exc:
        return fail(f"识别或输入异常：{type(exc).__name__}: {exc}")
    return fail("等待超时；未能验证目标世界或菜单关闭")


def get_world_change_loc():
    guanqia_loc = ClickUtils.get_img_location(CommonConstants.guanqia_img)
    if guanqia_loc is not None:
        return Point(guanqia_loc.x - 43, guanqia_loc.y + 50)
    return None

def get_hao_loc(*, raise_on_error=False):
    global hao_logo_list
    if not hao_logo_list or len(hao_logo_list) == 0:
        for filename in os.listdir(CommonConstants.hao_logo_dir):
            hao_logo_list.append(filename)

    for filename in hao_logo_list:
        options = {"raise_on_error": True} if raise_on_error else {}
        loc = ClickUtils.get_img_location(CommonConstants.hao_logo_dir + filename, **options)
        if loc is not None:
            return loc
    return None

