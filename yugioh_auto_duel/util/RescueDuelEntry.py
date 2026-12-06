"""One authorized relative probe on the confirmed native rescue activity page."""

from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from constant import CommonConstants, DuelConstants, RescueDuelConstants
from util import ClickUtils
from util.TaskControl import checkpoint, sleep as task_sleep


# Existing templates and the supplied 2026-10-19 frame use the same native scale:
# upper center (441, 616), rescue owner center (438, 987), lower center (441, 706).
# Do not scale this offset using the game window width (which can include panels).
SECONDARY_ENTRY_Y_OFFSET = 90
STATE_POLLS = 4
SETTLEMENT_CLEAN_POLLS = 3
RESULT_MAX_ACTIONS = 10
SUMMON_MAX_OPEN_INPUTS = 3
PROJECT_ROOT = Path(__file__).resolve().parents[1]


class RescueEntryError(RuntimeError):
    """The rescue entry cannot be advanced safely."""


class Point(NamedTuple):
    x: int
    y: int


@dataclass(frozen=True)
class Observation:
    owner: bool = False
    upper: Point | None = None
    dialogue: bool = False
    ready: Point | None = None
    support_items: bool = False
    close: Point | None = None
    duel_disk: bool = False
    duel_disk_use: Point | None = None
    duel_disk_disabled: bool = False
    summon: Point | None = None
    summon_unavailable: bool = False
    permit_use: Point | None = None
    high_level_use: Point | None = None
    permit_disabled: bool = False
    summon_items_exhausted: bool = False
    appeared: Point | None = None
    rescue: Point | None = None
    scroll_anchor: Point | None = None
    matching: bool = False
    results: bool = False
    result_action: Point | None = None
    result_kind: str | None = None
    activity_clear: bool = False
    battle_end: Point | None = None

    @property
    def blocked(self):
        return self.support_items or self.matching or self.results

    @property
    def progressed(self):
        return not self.blocked and not self.owner and (self.dialogue or self.ready is not None)

    @property
    def rescue_progressed(self):
        return not self.blocked and (self.dialogue or self.ready is not None)

    @property
    def activity_state_known(self):
        return self.upper is not None or self.summon is not None or self.summon_unavailable


def _locate(image_path, frame):
    try:
        return ClickUtils.pyautogui.locate(
            str(PROJECT_ROOT / image_path), frame, confidence=0.9
        )
    except ClickUtils.pyautogui.ImageNotFoundException:
        return None


def _center(box, origin):
    return Point(int(origin[0] + box.left + box.width // 2),
                 int(origin[1] + box.top + box.height // 2))


def _undimmed_control(image_path, frame, box):
    """Correlation ignores dark overlays; compare bright pixels at its match.

    This examines the existing rescue owner/section title, never the variable
    extra entry. Native clear owners retain >=0.85 of template brightness;
    participants-modal backgrounds retain about 0.21. Require a wide margin.
    """
    from PIL import Image, ImageOps

    with Image.open(PROJECT_ROOT / image_path) as template:
        expected = ImageOps.grayscale(template)
        observed = ImageOps.grayscale(frame.crop((box.left, box.top,
                                                  box.left + box.width, box.top + box.height)))
        reference = expected.tobytes()
        actual = observed.tobytes()
        bright = [(want, got) for want, got in zip(reference, actual) if want >= 170]
        return bool(bright) and sum(got for _, got in bright) >= 0.65 * sum(want for want, _ in bright)


def _visible_rescue_section(frame):
    """Require the rescue heading and its aligned, activity-specific description."""
    section = _locate(RescueDuelConstants.rescue_section_header_img, frame)
    if section is None:
        return None
    # Native 2026-10-22 attachment: heading (169, 964), description (510, 976).
    # A heading or description alone must not claim a different activity.
    left, right = max(0, section.left + 320), min(frame.width, section.left + 590)
    top, bottom = max(0, section.top - 4), min(frame.height, section.top + 42)
    if right <= left or bottom <= top:
        return None
    description = _locate(RescueDuelConstants.rescue_section_description_img,
                          frame.crop((left, top, right, bottom)))
    return section if description is not None else None


def _ready_point(frame, origin, *, auto_only=False):
    top = round(frame.height * 0.75)
    ready_frame = frame.crop((0, top, frame.width, frame.height))
    for image_path in sorted((PROJECT_ROOT / DuelConstants.duel_logo_dir).glob("*.png")):
        if auto_only and not image_path.name.startswith("auto duel"):
            continue
        ready = _locate(image_path, ready_frame)
        if ready is not None:
            return _center(ready, (origin[0], origin[1] + top))
    return None


def _summon_unavailable(frame, owner, section):
    """Recognize the aligned find-boss instruction, never button absence alone."""
    if section is not None:
        left, top = section.left + 75, section.top - 245
    elif owner is not None:
        # Native no-summon frame: first rescue row (396,850), cue (258,543).
        left, top = owner.left - 160, owner.top - 330
    else:
        return False
    right, bottom = min(frame.width, left + 190), min(frame.height, top + 75)
    left, top = max(0, left), max(0, top)
    if right - left < 139 or bottom - top < 27:
        return False
    region = frame.crop((left, top, right, bottom))
    cue = _locate(RescueDuelConstants.find_boss_instruction_img, region)
    return (cue is not None
            and _undimmed_control(RescueDuelConstants.find_boss_instruction_img, region, cue))


def _matching_overlay(frame):
    text = _locate(RescueDuelConstants.matching_text_img, frame)
    if text is None:
        return False
    # Native failure frame: text (287,498), panel corner (128,384).
    # Text alone elsewhere and a cyan border alone never establish matching.
    left, right = max(0, text.left - 170), min(frame.width, text.left - 105)
    top, bottom = max(0, text.top - 125), min(frame.height, text.top - 65)
    if right <= left or bottom <= top:
        return False
    return _locate(RescueDuelConstants.matching_panel_corner_img,
                   frame.crop((left, top, right, bottom))) is not None


def _result_overlay(frame, origin):
    for path, kind in ((RescueDuelConstants.completed_rescue_banner_img, "completed_rescue"),
                       (RescueDuelConstants.completed_raid_banner_img, "completed_raid")):
        banner = _locate(path, frame)
        if banner is not None:
            # Assistance and own-boss victories have different interactive
            # banners. Only their positively observed centers authorize a tap.
            return Observation(results=True, result_action=_center(banner, origin), result_kind=kind)
    participants = _locate(RescueDuelConstants.participants_header_img, frame) is not None
    next_box = _locate(CommonConstants.next_step_img, frame)
    if next_box is not None:
        return Observation(results=True, result_action=_center(next_box, origin),
                           result_kind="participants" if participants else "next")
    # Keep the participants panel blocking during its Next-button animation.
    if participants:
        return Observation(results=True, result_kind="participants")
    for path in sorted((PROJECT_ROOT / CommonConstants.hao_logo_dir).glob("*.png")):
        good = _locate(path, frame)
        if good is not None:
            return Observation(results=True, result_action=_center(good, origin), result_kind="confirm")
    return None


def _summon_button_state(frame, use, offset):
    """Read the button body beside its matched Use, not the changing count.

    Native 2026-10-25 evidence: this strip is entirely blue for the available item
    and entirely neutral gray for insufficient permits. Missing/transitioning
    pixels stay unknown; text correlation alone also matches disabled buttons.
    This gate applies to support-item popups, never the variable own entry.
    """
    left, right = offset[0] + use.left - 70, offset[0] + use.left - 25
    top, bottom = offset[1] + use.top + 3, offset[1] + use.top + use.height - 3
    if left < 0 or top < 0 or right > frame.width or bottom > frame.height or bottom <= top:
        return None
    raw = frame.crop((left, top, right, bottom)).convert("RGB").tobytes()
    pixels = list(zip(raw[0::3], raw[1::3], raw[2::3]))
    blue = sum(b >= 70 and b - r >= 45 and b - g >= 35 for r, g, b in pixels)
    gray = sum(max(pixel) - min(pixel) <= 12 and 45 <= sum(pixel) / 3 <= 150
               for pixel in pixels)
    if blue >= 0.85 * len(pixels):
        return "enabled"
    if gray >= 0.85 * len(pixels):
        return "disabled"
    return None


def _completed_battle(frame, origin):
    """Good alone is generic; the aligned undimmed replay control proves end."""
    replay = _locate(RescueDuelConstants.completed_battle_replay_img, frame)
    if replay is None or not _undimmed_control(RescueDuelConstants.completed_battle_replay_img, frame, replay):
        return None
    left, right = max(0, replay.left + 280), min(frame.width, replay.left + 560)
    top, bottom = max(0, replay.top + 80), min(frame.height, replay.top + 200)
    if right - left < 89 or bottom - top < 31:
        return None
    region = frame.crop((left, top, right, bottom))
    end = _locate(CommonConstants.end_duel_img, region)
    if end is not None and _undimmed_control(CommonConstants.end_duel_img, region, end):
        return _center(end, (origin[0] + left, origin[1] + top))
    return None


def detect_entry(frame, origin=(0, 0), *, summoning=False, rescuing=False):
    """Observe the support overlay and page controls, never the lower entry."""
    header = _locate(RescueDuelConstants.support_items_header_img, frame)
    owner = _locate(RescueDuelConstants.rescue_duel_img, frame)
    section = _visible_rescue_section(frame)
    if _matching_overlay(frame):
        return Observation(matching=True)
    if rescuing or summoning or owner is not None or section is not None:
        result = _result_overlay(frame, origin)
        if result is not None and result.result_kind != "confirm":
            return result
        if rescuing and header is None:
            battle_end = _completed_battle(frame, origin)
            if battle_end is not None:
                return Observation(battle_end=battle_end)
        if result is not None:
            return result
    if header is not None:
        # Native attachment: header center (411, 469), Close center (402, 702).
        # The title alone blocks all underlying controls. A Close elsewhere in
        # the game is never sufficient to authorize this overlay's dismissal.
        header_x = header.left + header.width // 2
        header_y = header.top + header.height // 2
        left, right = max(0, header_x - 100), min(frame.width, header_x + 100)
        top, bottom = max(0, header_y + 200), min(frame.height, header_y + 280)
        close = None
        if right > left and bottom > top:
            box = _locate(CommonConstants.close_button_img, frame.crop((left, top, right, bottom)))
            if box is not None:
                close = _center(box, (origin[0] + left, origin[1] + top))
        duel_disk = duel_disk_disabled = False
        duel_disk_use = None
        if close is not None:
            # One-row disk only: native title center (433,407), name (299,439),
            # Use (445,544). Counts and the extra entry's name are not matched.
            name_left, name_right = max(0, header_x - 155), min(frame.width, header_x - 20)
            name_top, name_bottom = max(0, header_y + 20), min(frame.height, header_y + 85)
            if name_right - name_left >= 75 and name_bottom - name_top >= 25:
                name_frame = frame.crop((name_left, name_top, name_right, name_bottom))
                name = _locate(RescueDuelConstants.duel_disk_name_img, name_frame)
                duel_disk = (name is not None and _undimmed_control(
                    RescueDuelConstants.duel_disk_name_img, name_frame, name))
            cx, cy = close.x - origin[0], close.y - origin[1]
            use_left, use_right = max(0, cx - 30), min(frame.width, cx + 170)
            use_top, use_bottom = max(0, cy - 115), min(frame.height, cy - 45)
            if duel_disk and use_right - use_left >= 43 and use_bottom - use_top >= 22:
                use = _locate(RescueDuelConstants.use_img,
                              frame.crop((use_left, use_top, use_right, use_bottom)))
                if use is not None:
                    state = _summon_button_state(frame, use, (use_left, use_top))
                    if state == "enabled":
                        duel_disk_use = _center(use, (origin[0] + use_left, origin[1] + use_top))
                    duel_disk_disabled = state == "disabled"
        permit_use = high_level_use = None
        permit_disabled = exhausted = False
        if close is None:
            # The summon dialog has two rows, unlike the one-row duel-disk
            # dialog. Locate its taller Close even outside summoning so a
            # restarted task can dismiss its previous popup safely. Resource
            # actions below still require established summoning context.
            top, bottom = max(0, header_y + 300), min(frame.height, header_y + 390)
            if right > left and bottom > top:
                box = _locate(CommonConstants.close_button_img,
                              frame.crop((left, top, right, bottom)))
                if box is not None:
                    close = _center(box, (origin[0] + left, origin[1] + top))
                    cx, cy = close.x - origin[0], close.y - origin[1]
                    use_left, use_right = max(0, cx - 30), min(frame.width, cx + 170)
                    use_top, use_bottom = max(0, cy - 115), min(frame.height, cy - 45)
                    if summoning and use_right > use_left and use_bottom > use_top:
                        lower_frame = frame.crop((use_left, use_top, use_right, use_bottom))
                        use = _locate(RescueDuelConstants.use_img, lower_frame)
                        high_level_top, high_level_bottom = max(0, cy - 280), min(frame.height, cy - 190)
                        upper_frame = frame.crop((use_left, high_level_top, use_right, high_level_bottom))
                        high_level = _locate(RescueDuelConstants.use_img, upper_frame)
                        if (use is not None and high_level is not None
                                and abs(use.left - high_level.left) <= 30
                                and 130 <= use.top + use_top - high_level.top - high_level_top <= 180):
                            # Classify with full-frame coordinates so the body
                            # strip left of the narrow search remains visible.
                            lower_state = _summon_button_state(frame, use, (use_left, use_top))
                            upper_state = _summon_button_state(frame, high_level, (use_left, high_level_top))
                            # The description identifies the generic effect,
                            # independent of each event's item name and icon.
                            upper_x, upper_y = high_level.left + use_left, high_level.top + high_level_top
                            cue_left, cue_right = max(0, upper_x - 180), max(0, upper_x - 50)
                            cue_top, cue_bottom = max(0, upper_y - 65), max(0, upper_y - 15)
                            high_level_cue = None
                            # The native three-character cue is 66x25. A
                            # clipped search band cannot match it and must not
                            # make the independent ordinary permit path fail.
                            if cue_right - cue_left >= 66 and cue_bottom - cue_top >= 25:
                                high_level_cue = _locate(RescueDuelConstants.high_level_summon_img,
                                    frame.crop((cue_left, cue_top, cue_right, cue_bottom)))
                            if lower_state == "enabled":
                                permit_use = _center(use, (origin[0] + use_left, origin[1] + use_top))
                            permit_disabled = lower_state == "disabled"
                            if high_level_cue is not None and permit_disabled and upper_state == "enabled":
                                high_level_use = _center(high_level, (origin[0] + use_left, origin[1] + high_level_top))
                            exhausted = (high_level_cue is not None and permit_disabled
                                         and upper_state == "disabled")
        # The title is shared with other activities. Retain independent rescue
        # ownership even though the overlay blocks all background actions.
        return Observation(owner=owner is not None or section is not None,
                           support_items=True, close=close, permit_use=permit_use,
                           duel_disk=duel_disk, duel_disk_use=duel_disk_use,
                           duel_disk_disabled=duel_disk_disabled,
                           high_level_use=high_level_use, permit_disabled=permit_disabled,
                           summon_items_exhausted=exhausted)

    if summoning:
        appeared = _locate(RescueDuelConstants.appeared_img, frame)
        if appeared is not None:
            return Observation(appeared=_center(appeared, origin))

    rescue = None
    anchor = _center(section or owner, origin) if section is not None or owner is not None else None
    if rescuing:
        # Dialogue/final preparation may retain the activity beneath it. These
        # forward states take precedence over a background rescue row.
        dialogue = _locate(CommonConstants.dialog_mark_img, frame) is not None
        # An ordinary "决斗" suffix can belong to either activity entry. Only
        # an explicit auto-duel option can override a still-visible activity.
        ready = _ready_point(frame, origin, auto_only=owner is not None or section is not None)
        if dialogue or ready is not None:
            return Observation(owner=owner is not None or section is not None,
                               dialogue=dialogue, ready=ready)
        if section is not None:
            left, right = max(0, section.left + 100), min(frame.width, section.left + 450)
            top, bottom = max(0, section.top + 45), min(frame.height, section.top + 360)
            if right > left and bottom > top:
                row = _locate(RescueDuelConstants.rescue_duel_img,
                              frame.crop((left, top, right, bottom)))
                if row is not None:
                    rescue = _center(row, (origin[0] + left, origin[1] + top))
        elif owner is not None:
            # Legacy layouts already expose the specific rescue control.
            rescue = _center(owner, origin)

    if owner is not None:
        clear = (_undimmed_control(RescueDuelConstants.rescue_section_header_img, frame, section)
                 if section is not None else
                 _undimmed_control(RescueDuelConstants.rescue_duel_img, frame, owner))
        # Restrict the ordinary label search to its known position above this
        # owner. In particular, the lower entry's shared suffix is outside it.
        owner_x = owner.left + owner.width // 2
        owner_y = owner.top + owner.height // 2
        left = max(0, owner_x - 2 * owner.width)
        right = min(frame.width, owner_x + 2 * owner.width)
        top = max(0, round(owner_y - 16 * owner.height))
        bottom = min(frame.height, round(owner_y - 11.5 * owner.height))
        if right <= left or bottom <= top:
            return Observation(owner=True, activity_clear=clear)
        upper = _locate(RescueDuelConstants.duel_img,
                        frame.crop((left, top, right, bottom)))
        point = _center(upper, (origin[0] + left, origin[1] + top)) if upper else None
        if point is not None and abs(point.x - (origin[0] + owner_x)) > owner.width:
            point = None
        summon = _locate(RescueDuelConstants.appear_immediately_img, frame) if point is None else None
        return Observation(owner=True, activity_clear=clear, upper=point,
                           summon=_center(summon, origin) if summon is not None else None,
                           summon_unavailable=(clear and point is None and summon is None
                                               and _summon_unavailable(frame, owner, section)),
                           rescue=rescue, scroll_anchor=anchor)

    if section is not None:
        clear = _undimmed_control(RescueDuelConstants.rescue_section_header_img, frame, section)
        # This owner is the section heading, not the lower rescue button, so it
        # needs its own geometry. Upper center (450, 691); the crop ends at 734,
        # before the extra entry around y=781. Never inspect that entry's name.
        left, right = max(0, section.left + 180), min(frame.width, section.left + 380)
        top, bottom = max(0, section.top - 320), min(frame.height, section.top - 230)
        if right <= left or bottom <= top:
            return Observation(owner=True, activity_clear=clear)
        upper = _locate(RescueDuelConstants.duel_img,
                        frame.crop((left, top, right, bottom)))
        point = _center(upper, (origin[0] + left, origin[1] + top)) if upper else None
        summon = _locate(RescueDuelConstants.appear_immediately_img, frame) if point is None else None
        return Observation(owner=True, activity_clear=clear, upper=point,
                           summon=_center(summon, origin) if summon is not None else None,
                           summon_unavailable=(clear and point is None and summon is None
                                               and _summon_unavailable(frame, owner, section)),
                           rescue=rescue, scroll_anchor=anchor)

    dialogue = _locate(CommonConstants.dialog_mark_img, frame) is not None
    # The rescue activity's ordinary label is never accepted as a ready option.
    # Only inspect these existing controls after its owning page has disappeared.
    return Observation(dialogue=dialogue, ready=_ready_point(frame, origin))


def _observe(*, summoning=False, rescuing=False):
    import pygetwindow
    from PIL import ImageGrab

    windows = [window for window in pygetwindow.getWindowsWithTitle("Yu-Gi-Oh! DUEL LINKS")
               if window.title == "Yu-Gi-Oh! DUEL LINKS"]
    if len(windows) != 1:
        raise RescueEntryError(f"救援页面的游戏窗口数量异常：{len(windows)}")
    window = windows[0]
    if window.isMinimized or window.width <= 0 or window.height <= 0:
        raise RescueEntryError("救援页面的游戏窗口不可用")
    if not window.isActive:
        window.activate()
        task_sleep(0.2)
    left, top = window.left, window.top
    frame = ImageGrab.grab(
        bbox=(left, top, left + window.width, top + window.height), all_screens=True
    )
    return detect_entry(frame, origin=(left, top), summoning=summoning, rescuing=rescuing)


def _stable_observation(*, summoning=False, rescuing=False):
    while True:
        generation = checkpoint()
        if rescuing:
            observation = _observe(rescuing=True)
        else:
            observation = _observe(summoning=True) if summoning else _observe()
        if checkpoint() == generation:
            return generation, observation


def _click_entry(*, lower):
    while True:
        generation, observation = _owned_observation()
        if observation.support_items:
            return observation
        if observation.progressed:
            return observation
        if not observation.owner or observation.upper is None:
            raise RescueEntryError("无法确认救援页面及普通决斗入口，停止当前任务")
        if checkpoint() != generation:
            continue
        x, y = observation.upper
        # Direct input follows the generation guard, with no intervening helper
        # checkpoint that could resume with the captured coordinates stale.
        ClickUtils.pyautogui.click(
            x, y + (SECONDARY_ENTRY_Y_OFFSET if lower else 0),
            clicks=1, interval=0.2, duration=0.2, button="left"
        )
        task_sleep(1)
        return None


def _wait_for_progress(*, allow_support_items=True):
    for _ in range(STATE_POLLS):
        _, observation = _owned_observation()
        if observation.progressed or (allow_support_items and observation.support_items):
            return observation
        task_sleep(1)
    if not observation.support_items and observation.owner and observation.upper is not None:
        return observation
    raise RescueEntryError("救援入口点击后的页面状态未知，停止当前任务")


def _close_support_items(*, rescue_confirmed=False):
    """Dismiss at most once, using a fresh aligned Close; never spend an item."""
    for _ in range(STATE_POLLS):
        generation, observation = _owned_observation()
        if not observation.support_items:
            if observation.progressed or (observation.owner and observation.upper is not None):
                return observation
        elif observation.close is not None:
            if not (rescue_confirmed or observation.owner):
                raise RescueEntryError("无法确认支持物品弹窗属于救援活动，停止当前任务")
            if checkpoint() != generation:
                continue
            ClickUtils.pyautogui.click(
                *observation.close, clicks=1, interval=0.2, duration=0.2, button="left"
            )
            task_sleep(1)
            return _wait_for_progress(allow_support_items=False)
        task_sleep(1)
    raise RescueEntryError("无法确认支持物品弹窗的关闭按钮，停止当前任务")


def _handle_support_items(*, use_duel_disk=False, rescue_confirmed=False):
    """Apply the panel policy with at most one freshly observed disk Use."""
    if not use_duel_disk:
        print("救援活动：关闭支持物品弹窗，改用普通决斗入口")
        return _close_support_items(rescue_confirmed=rescue_confirmed)
    for _ in range(STATE_POLLS):
        generation, observation = _owned_observation()
        if not observation.support_items:
            if observation.progressed or (observation.owner and observation.upper is not None):
                return observation
        elif rescue_confirmed or observation.owner:
            if observation.duel_disk and observation.duel_disk_disabled:
                print("救援活动：决斗盘不可用，关闭弹窗并改用普通决斗入口")
                return _close_support_items(rescue_confirmed=True)
            if (observation.duel_disk and observation.close is not None
                    and observation.duel_disk_use is not None):
                if checkpoint() != generation:
                    continue
                print("救援活动：按面板设置使用决斗盘")
                ClickUtils.pyautogui.click(
                    *observation.duel_disk_use, clicks=1, interval=0.2, duration=0.2, button="left"
                )
                task_sleep(1)
                progressed = _wait_for_progress(allow_support_items=False)
                if not progressed.progressed:
                    raise RescueEntryError("使用决斗盘后未确认对话或准备页面，停止当前任务")
                return progressed
        else:
            raise RescueEntryError("无法确认支持物品弹窗属于救援活动，停止当前任务")
        task_sleep(1)
    raise RescueEntryError("未确认决斗盘及其使用按钮的可用状态，停止当前任务")


def _summon_own_boss(*, allow_high_level=False):
    """Use one item; None means confirmed exhaustion or unmet conditions.

    Exhaustion requires a clean close; unmet conditions require the known page
    before any item use. Only the panel enables these assistance fallbacks.
    Default SpecialEvent callers retain their ordinary-permit policy.
    """
    stage = "open"
    open_inputs = 0
    result_progress = SettlementProgress()
    exhausted_clean = 0
    entry_clean = 0
    entry_generation = None
    permit_popup_seen = False
    for _ in range(STATE_POLLS * 4):
        generation, observation = (_owned_observation(summoning=True, result_progress=result_progress) if stage == "open"
                                   else _stable_observation(summoning=True))
        point = None
        next_stage = stage
        if observation.results:
            exhausted_clean = 0
            entry_clean = 0
            generation, observation = _owned_observation(summoning=True, result_progress=result_progress)
        if stage == "permit" and observation.support_items:
            permit_popup_seen = True
        if generation != entry_generation:
            entry_clean = 0
            entry_generation = generation
        clean_summon_page = (observation.owner and observation.activity_clear and not observation.blocked
                             and not observation.rescue_progressed and observation.upper is None
                             and observation.summon is not None)
        if stage == "permit" and clean_summon_page:
            entry_clean += 1
        else:
            entry_clean = 0
        if stage == "exhausted_page":
            if (not observation.blocked and observation.owner and observation.activity_clear
                    and observation.upper is None
                    and (observation.summon is not None or observation.summon_unavailable)):
                exhausted_clean += 1
                if exhausted_clean >= SETTLEMENT_CLEAN_POLLS:
                    return None
            else:
                exhausted_clean = 0
        elif (not observation.blocked and observation.owner and observation.activity_clear
                and observation.upper is not None):
            return observation
        elif (allow_high_level and stage in ("open", "permit") and not observation.blocked
              and observation.owner and observation.activity_clear and observation.summon_unavailable):
            # No resource input has been submitted in these stages. The known
            # unmet-condition page cannot be fixed by clicking a missing summon.
            return None
        if stage == "open":
            if clean_summon_page:
                point, next_stage = observation.summon, "permit"
        elif (stage in ("permit", "appeared") and not observation.blocked
              and observation.appeared is not None):
            # The game may skip the permit dialog after our submitted open.
            # Accept positive later success instead of forcing another spend.
            point, next_stage = observation.appeared, "page"
        elif stage == "permit":
            if observation.support_items and observation.close is not None:
                if observation.permit_use is not None:
                    print("救援召唤：使用普通决斗许可申请")
                    point, next_stage = observation.permit_use, "appeared"
                elif allow_high_level and observation.permit_disabled and observation.high_level_use is not None:
                    print("救援召唤：普通许可不足，使用高等级召唤道具让副本出现")
                    point, next_stage = observation.high_level_use, "appeared"
                elif allow_high_level and observation.summon_items_exhausted:
                    point, next_stage = observation.close, "exhausted_page"
            elif (entry_clean >= SETTLEMENT_CLEAN_POLLS and open_inputs < SUMMON_MAX_OPEN_INPUTS):
                # An ignored/delayed input is recoverable even without prior
                # results. Only stable fresh activity before Use allows retry.
                point = observation.summon
        if point is not None:
            if checkpoint() != generation:
                entry_clean = 0
                entry_generation = None
                continue
            ClickUtils.pyautogui.click(
                *point, clicks=1, interval=0.2, duration=0.2, button="left"
            )
            if stage == "open" or (stage == "permit" and next_stage == "permit"):
                open_inputs += 1
            entry_clean = 0
            stage = next_stage
        task_sleep(1)
    # A confirmation submitted on the last permitted poll still gets one
    # observation of its result, without allowing another action.
    _, observation = _owned_observation(summoning=True, result_progress=result_progress)
    if stage == "permit" and observation.support_items:
        permit_popup_seen = True
    if (stage != "exhausted_page" and not observation.blocked
            and observation.owner and observation.activity_clear
            and observation.upper is not None):
        return observation
    if (stage == "permit" and not permit_popup_seen and observation.owner and observation.activity_clear
            and not observation.blocked and not observation.rescue_progressed
            and observation.summon is not None):
        raise RescueEntryError(f"召唤入口点击{open_inputs}次后仍未打开物品弹窗或出现提示，停止当前任务")
    expected = {
        "open": "让它立刻出现入口",
        "permit": "召唤物品的可用状态及使用按钮，请检查物品数量",
        "appeared": "使用召唤物品后的副本出现提示",
        "page": "副本出现后的普通决斗入口",
        "exhausted_page": "物品耗尽关闭弹窗后的稳定活动页",
    }[stage]
    raise RescueEntryError(f"未确认{expected}，停止当前任务")


def select_rescue_entry(duel, *, required=False, summon_if_absent=True, use_duel_disk=False):
    """Select own entry, preserving auto-summon as the default event policy.

    A confirmed rescue page gets one lower probe and at most one ordinary
    fallback. An already-open support overlay skips the lower probe entirely.
    Positive dialogue/ready progress is handed to BaseDuel normally.
    With summon_if_absent=False, a positive no-boss state returns False so the
    dedicated rotation scheduler keeps exclusive control over summoning.
    Only a dedicated panel call opts into one-row duel-disk spending.
    """
    try:
        _, observation = _owned_observation()
        if observation.support_items:
            if not observation.owner:
                if not required:
                    return False
                raise RescueEntryError("无法确认支持物品弹窗属于救援活动，停止当前任务")
            observation = _handle_support_items(use_duel_disk=use_duel_disk, rescue_confirmed=True)
        elif not observation.owner:
            if not required:
                return False
            if not observation.progressed:
                raise RescueEntryError("未确认救援活动页面，停止当前任务")
        else:
            if observation.upper is None:
                if observation.summon is None:
                    raise RescueEntryError("救援页面的普通决斗入口无法确认，停止当前任务")
                if not summon_if_absent:
                    return False
                print("救援活动：没有自己的副本，先使用决斗许可申请让它出现")
                observation = _summon_own_boss()
            print("救援活动：优先试点下方额外入口一次")
            observation = _click_entry(lower=True) or _wait_for_progress()
            if observation.support_items:
                observation = _handle_support_items(use_duel_disk=use_duel_disk, rescue_confirmed=True)
        if not observation.progressed:
            print("仍在救援页面，重新定位并点击普通决斗入口")
            observation = _click_entry(lower=False) or _wait_for_progress()
        if not observation.progressed:
            raise RescueEntryError("普通救援入口点击后仍未进入对话或准备页面")
        duel.runtime_context.duel_loc = observation.ready
        return True
    except Exception as exc:
        duel.runtime_context.duel_success_flag = False
        if isinstance(exc, RescueEntryError):
            raise
        raise RescueEntryError("救援入口截图、识别或点击失败，停止当前任务") from exc


def observe_rescue_page():
    """Read an unmodified frame, including dialogue above an activity page."""
    return _stable_observation(rescuing=True)[1]


def _scroll_activity(generation, observation, amount):
    if (not observation.owner or not observation.activity_clear or observation.blocked
            or observation.rescue_progressed or observation.scroll_anchor is None):
        raise RescueEntryError("无法确认救援活动的滚动区域，停止当前任务")
    if checkpoint() != generation:
        return False
    ClickUtils.pyautogui.scroll(amount, x=observation.scroll_anchor.x,
                               y=observation.scroll_anchor.y)
    task_sleep(1)
    return True


def _click_observed_result(observation):
    print("处理救援后续结算，重新确认活动页")
    ClickUtils.pyautogui.click(
        *observation.result_action, clicks=1, interval=0.2, duration=0.2, button="left"
    )


@dataclass
class SettlementProgress:
    """Evidence belongs to one battle, not one temporarily clean frame."""
    actions: int = 0


def settle_rescue_results(duel, progress, *, wait_for_completion=False):
    """Drain raid results; only an undimmed activity can unlock completion.

    Reward/dialogue processing may call this before raid results have arrived.
    A nonwaiting call yields on absence so BaseDuel can process those pages.
    Once the activity is visible, the waiting gate owns it until a clean,
    undimmed activity is positively observed. Result pages can be optional;
    neither a fixed Next count nor a mandatory final OK establishes completion.
    """
    clean = 0
    try:
        for _ in range(STATE_POLLS * (RESULT_MAX_ACTIONS + 1)):
            generation, observation = _stable_observation(rescuing=True)
            if observation.results:
                clean = 0
                if observation.result_action is not None:
                    if progress.actions >= RESULT_MAX_ACTIONS:
                        raise RescueEntryError("救援结算连续处理10次仍未结束，停止当前任务")
                    if checkpoint() != generation:
                        continue
                    _click_observed_result(observation)
                    progress.actions += 1
                task_sleep(1)
                continue
            if not wait_for_completion:
                return observation
            if (observation.activity_clear and observation.owner and not observation.blocked
                    and not observation.rescue_progressed):
                if observation.activity_state_known:
                    clean += 1
                    if clean >= SETTLEMENT_CLEAN_POLLS:
                        return observation
                    task_sleep(1)
                    continue
                if _scroll_activity(generation, observation, 5):
                    continue
            clean = 0
            task_sleep(1)
        raise RescueEntryError("未确认救援结算后的无遮挡活动页，停止当前任务")
    except Exception as exc:
        duel.runtime_context.duel_success_flag = False
        if isinstance(exc, RescueEntryError):
            raise
        raise RescueEntryError("救援结算截图、识别或点击失败，停止当前任务") from exc


def _owned_observation(*, summoning=False, result_progress=None):
    """Guard the actual own-entry input against foreground arriving late."""
    result_progress = result_progress if result_progress is not None else SettlementProgress()
    clean = 0
    recovering_results = False
    polls = 0
    while polls < STATE_POLLS * (RESULT_MAX_ACTIONS + 1):
        generation, observation = (_stable_observation(summoning=True) if summoning
                                   else _stable_observation())
        if observation.matching:
            # The positive panel, including one encountered at an own-entry
            # boundary, owns the screen until it disappears. No own input.
            task_sleep(1)
            continue
        polls += 1
        if observation.results:
            recovering_results = True
            clean = 0
            if observation.result_action is not None:
                if result_progress.actions >= RESULT_MAX_ACTIONS:
                    raise RescueEntryError("救援结算连续处理10次仍未结束，停止当前任务")
                if checkpoint() != generation:
                    continue
                _click_observed_result(observation)
                result_progress.actions += 1
        elif observation.owner and not observation.blocked and not observation.activity_clear:
            # No header/button may be visible during a modal animation. A
            # dimmed but correlating activity still cannot authorize input.
            clean = 0
        elif not recovering_results:
            return generation, observation
        elif ((not observation.blocked and (observation.progressed or (
                observation.owner and observation.activity_clear
                and observation.activity_state_known)))
              or (summoning and (observation.appeared is not None or (
                  observation.support_items and observation.close is not None
                  and (observation.permit_use is not None or observation.high_level_use is not None
                       or observation.summon_items_exhausted))))):
            clean += 1
            if clean >= SETTLEMENT_CLEAN_POLLS:
                return generation, observation
        else:
            clean = 0
        task_sleep(1)
    raise RescueEntryError("救援结算后未确认稳定活动页，停止当前任务")


def observe_rescue_activity(duel, *, stable_polls=1):
    """Require positive own-boss or no-boss evidence; scroll only on its page."""
    try:
        scrolls = 0
        clean = 0
        result_actions = 0
        support_closed = False
        for _ in range(STATE_POLLS * 4 + stable_polls):
            generation, observation = _stable_observation(rescuing=True)
            if observation.support_items:
                clean = 0
                if (not support_closed and observation.owner and observation.close is not None):
                    if checkpoint() != generation:
                        continue
                    ClickUtils.pyautogui.click(
                        *observation.close, clicks=1, interval=0.2, duration=0.2, button="left"
                    )
                    support_closed = True
                task_sleep(1)
                continue
            if observation.results:
                clean = 0
                if observation.result_action is not None:
                    if result_actions >= RESULT_MAX_ACTIONS:
                        raise RescueEntryError("救援结算连续处理10次仍未结束，停止当前任务")
                    if checkpoint() != generation:
                        continue
                    _click_observed_result(observation)
                    result_actions += 1
                task_sleep(1)
                continue
            if (observation.owner and observation.activity_clear and not observation.blocked
                    and not observation.rescue_progressed):
                if observation.activity_state_known:
                    clean += 1
                    if clean >= max(stable_polls, SETTLEMENT_CLEAN_POLLS if support_closed else 1):
                        return observation
                    task_sleep(1)
                    continue
                if scrolls < STATE_POLLS:
                    scrolls += bool(_scroll_activity(generation, observation, 5))
                    continue
            clean = 0
            task_sleep(1)
        raise RescueEntryError("未确认救援活动自己的副本状态，停止当前任务")
    except Exception as exc:
        duel.runtime_context.duel_success_flag = False
        if isinstance(exc, RescueEntryError):
            raise
        raise RescueEntryError("救援活动截图、识别或滚动失败，停止当前任务") from exc


def summon_own_boss(duel):
    try:
        observation = observe_rescue_activity(duel, stable_polls=SETTLEMENT_CLEAN_POLLS)
        if observation.summon_unavailable:
            return None
        return _summon_own_boss(allow_high_level=True)
    except Exception as exc:
        duel.runtime_context.duel_success_flag = False
        if isinstance(exc, RescueEntryError):
            raise
        raise RescueEntryError("救援副本召唤失败，停止当前任务") from exc


def wait_for_rescue_entry(duel, *, confirmed_request=False):
    """Wait for preparation(False) or known battle end(True) after a request."""
    started = confirmed_request
    scrolls = 0
    initial_polls = 0
    try:
        while True:
            generation, observation = _stable_observation(rescuing=True)
            if observation.matching:
                print("救援决斗：正在寻找能够救援的决斗，继续等待")
                started = True
                task_sleep(1)
                continue
            if observation.results:
                raise RescueEntryError("救援入口仍有未完成结算，停止当前任务")
            if observation.support_items:
                raise RescueEntryError("救援阶段出现未授权的支持物品弹窗，停止当前任务")
            if started and observation.battle_end is not None:
                duel.runtime_context.duel_loc = None
                return True
            if observation.rescue_progressed:
                duel.runtime_context.duel_loc = observation.ready
                return False
            if observation.owner and observation.activity_clear and observation.rescue is not None:
                if checkpoint() != generation:
                    continue
                ClickUtils.pyautogui.click(
                    *observation.rescue, clicks=1, interval=0.2, duration=0.2, button="left"
                )
                started = True
            elif not started:
                if observation.owner and observation.activity_clear and scrolls < STATE_POLLS:
                    scrolls += bool(_scroll_activity(generation, observation, -5))
                    continue
                initial_polls += 1
                if initial_polls >= STATE_POLLS:
                    raise RescueEntryError("未确认救援栏目中的救援决斗按钮，停止当前任务")
            # A successful capture without a forward control is a valid
            # matching/wait state ONLY for a positively confirmed request,
            # including one inherited from an earlier matching helper.
            task_sleep(1)
    except Exception as exc:
        duel.runtime_context.duel_success_flag = False
        if isinstance(exc, RescueEntryError):
            raise
        raise RescueEntryError("救援决斗截图、识别或点击失败，停止当前任务") from exc


def wait_for_matching_overlay(duel):
    """Only a positive matching panel permits unlimited foreground waiting."""
    waited = False
    try:
        while True:
            _, observation = _stable_observation(rescuing=True)
            if not observation.matching:
                return waited
            if not waited:
                print("救援决斗：正在寻找能够救援的决斗，继续等待")
            waited = True
            task_sleep(1)
    except Exception as exc:
        duel.runtime_context.duel_success_flag = False
        if isinstance(exc, RescueEntryError):
            raise
        raise RescueEntryError("救援匹配截图或识别失败，停止当前任务") from exc
