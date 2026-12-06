"""Coordinate-only card selection, plus an optional legacy visual workflow."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from threading import Event
from typing import Callable, Optional, Protocol

from constant import CardJewelConvertConstants as Constants
from util.TaskControl import checkpoint, wait_event


class SortDirection(str, Enum):
    ASCENDING = "ascending"
    DESCENDING = "descending"


class CardJewelConversionError(RuntimeError):
    """An expected visual or input boundary could not be confirmed."""


class CardJewelConversionCancelled(CardJewelConversionError):
    """The user requested cooperative cancellation."""


@dataclass(frozen=True)
class ConversionResult:
    requested_rounds: int
    successful_rounds: int
    rarity: str
    stopped_reason: str = ""
    last_state: str = "initializing"

    @property
    def completed(self) -> bool:
        return (
            self.successful_rounds == self.requested_rounds
            and not self.stopped_reason
        )


@dataclass(frozen=True)
class SelectionResult:
    """Input submission result; does not claim a verified jewel conversion."""

    submitted: bool = False
    clicked_copies: int = 0
    scrolls: int = 0
    stopped_reason: str = ""
    last_state: str = "initializing_selection"


class VisionAdapter(Protocol):
    def ready(self) -> bool: ...

    def ensure_window(self) -> bool: ...

    def list_expanded(self) -> Optional[bool]: ...

    def has_state(self, state: str) -> bool: ...

    def state_presence(self, state: str) -> Optional[bool]: ...

    def read_sort_direction(self) -> Optional[SortDirection]: ...

    def selected_rarities(self) -> Optional[set[str]]: ...

    def copy_grid_ready(self) -> bool: ...

    def selected_copy_count(self) -> Optional[int]: ...

    def confirmation_quantity(self) -> Optional[int]: ...


class InputAdapter(Protocol):
    def ensure_coordinate_window(self) -> bool: ...

    def click_pixel(self, point: tuple[int, int]) -> bool: ...

    def move_selection_cursor(self) -> bool: ...

    def scroll_selection(self) -> bool: ...

    def click(self, action: str, value: Optional[str] = None) -> bool: ...

    def scroll_down(self, area: str) -> bool: ...

    def click_copy(self, index: int) -> bool: ...


class CardJewelConverter:
    """Drive the filter/sort/conversion states through injectable adapters."""

    def __init__(
        self,
        vision: Optional[VisionAdapter] = None,
        input_adapter: Optional[InputAdapter] = None,
        logger: Callable[[str], None] = print,
        wait_attempts: int = Constants.STATE_WAIT_ATTEMPTS,
        wait_interval: float = Constants.STATE_WAIT_INTERVAL_SECONDS,
    ):
        if vision is None or input_adapter is None:
            desktop_adapter = DesktopCardJewelAdapter(logger=logger)
            vision = vision or desktop_adapter
            input_adapter = input_adapter or desktop_adapter
        self.vision = vision
        self.input = input_adapter
        self.logger = logger
        self.wait_attempts = wait_attempts
        self.wait_interval = wait_interval
        self._last_state = "initializing"

    def run_selection(
        self,
        stop_event: Optional[Event] = None,
        *,
        start_on_selection: bool = False,
    ) -> SelectionResult:
        """Submit one 30-click batch without screenshots or visual templates.

        Start on the target card's details page, or its copy-selection page
        when ``start_on_selection=True``. The caller owns page preparation.
        Stop immediately after clicking Convert; confirmations are untouched.
        """
        stop_event = stop_event or Event()
        clicked_copies = scrolls = 0
        self._last_state = "selection_window"
        try:
            self._check_cancelled(stop_event)
            if not self.input.ensure_coordinate_window():
                self._fail("需要完整可见的 1099×648 Duel Links 窗口", self._last_state)
            if not start_on_selection:
                self._last_state = "entering_copy_selection"
                self._selection_click(Constants.SELECTION_CONVERT_POINT, stop_event)
                self._selection_wait(stop_event, Constants.SELECTION_ENTRY_WAIT_SECONDS)

            self._last_state = "scrolling_copy_selection"
            self._check_cancelled(stop_event)
            if not self.input.move_selection_cursor():
                self._fail("无法把指针移入副本滚动区", self._last_state)
            for _ in range(Constants.COPY_SELECTION_SCROLLS):
                self._check_cancelled(stop_event)
                if not self.input.scroll_selection():
                    self._fail("副本选择页向下滚动失败", self._last_state)
                scrolls += 1
                self._selection_wait(stop_event, Constants.SELECTION_SCROLL_WAIT_SECONDS)

            self._last_state = "clicking_30_copies"
            for point in Constants.SELECTION_COPY_POINTS:
                self._selection_click(point, stop_event)
                clicked_copies += 1
                self._selection_wait(stop_event, Constants.SELECTION_CLICK_WAIT_SECONDS)

            self._last_state = "submitting_selection"
            self._selection_wait(stop_event, Constants.SELECTION_SUBMIT_WAIT_SECONDS)
            self._selection_click(Constants.SELECTION_CONVERT_POINT, stop_event)
            self._last_state = "selection_submitted"
            self.logger("[卡片转换] 已下滚 5 次、点击 30 个位置并点击转换；未验证转换结果")
            return SelectionResult(True, clicked_copies, scrolls, last_state=self._last_state)
        except CardJewelConversionError as exc:
            self.logger(f"[卡片转换] 已停止：{exc}；已点击 {clicked_copies}/30 个位置")
            return SelectionResult(False, clicked_copies, scrolls, str(exc), self._last_state)

    def _selection_click(self, point: tuple[int, int], stop_event: Event) -> None:
        self._check_cancelled(stop_event)
        if not self.input.click_pixel(point):
            self._fail("固定位置点击失败", self._last_state)

    def _selection_wait(self, stop_event: Event, seconds: float) -> None:
        if wait_event(stop_event, seconds):
            raise CardJewelConversionCancelled("用户请求停止")

    def run(self, rarity: str, rounds: int, stop_event: Optional[Event] = None) -> ConversionResult:
        stop_event = stop_event or Event()
        successful_rounds = 0
        try:
            self._validate(rarity, rounds)
            self._check_cancelled(stop_event)
            if not self.vision.ready():
                self._fail("卡片转换视觉模板不完整，需要先完成界面校准", "calibration")
            if not self.vision.ensure_window():
                self._fail("未找到或无法激活 Duel Links 窗口", "window")

            self.logger(f"[卡片转换] 稀有度={rarity}，计划轮数={rounds}")
            self._configure_filter_and_sort(rarity, stop_event)

            for round_number in range(1, rounds + 1):
                self._check_cancelled(stop_event)
                self.logger(f"[卡片转换] 开始第 {round_number}/{rounds} 轮")
                self._verify_ready_list(stop_event)
                self._convert_one_round(stop_event)
                successful_rounds += 1
                self.logger(f"[卡片转换] 第 {round_number}/{rounds} 轮转换成功")
                self._leave_success_page(stop_event)

            return ConversionResult(
                requested_rounds=rounds,
                successful_rounds=successful_rounds,
                rarity=rarity,
                last_state=self._last_state,
            )
        except CardJewelConversionCancelled as exc:
            reason = str(exc)
            self.logger(f"[卡片转换] 已停止：{reason}；已成功 {successful_rounds}/{rounds} 轮")
            return ConversionResult(rounds, successful_rounds, rarity, reason, self._last_state)
        except CardJewelConversionError as exc:
            reason = str(exc)
            self.logger(f"[卡片转换] 安全停止：{reason}；已成功 {successful_rounds}/{rounds} 轮")
            return ConversionResult(rounds, successful_rounds, rarity, reason, self._last_state)

    @staticmethod
    def _validate(rarity: str, rounds: int) -> None:
        if rarity not in Constants.VALID_RARITIES:
            raise ValueError(f"不支持的卡片稀有度：{rarity}")
        if not isinstance(rounds, int) or isinstance(rounds, bool) or rounds <= 0:
            raise ValueError("运行轮数必须是正整数")

    def _configure_filter_and_sort(self, rarity: str, stop_event: Event) -> None:
        self._last_state = "configuring_filter"
        expanded = self.vision.list_expanded()
        if expanded is None:
            self._fail("无法判断筛选/排序区域是展开还是折叠", self._last_state)
        if not expanded:
            self._click("expand_list_controls", stop_event)
            self._wait_for_state("list_expanded", stop_event)

        self._click("open_filter", stop_event)
        self._wait_for_state("filter_dialog", stop_event)

        # Rarity controls are multi-select.  Clear the dialog before choosing
        # one so a previously selected R/SR/UR cannot silently remain active.
        self._click("reset_filter", stop_event)

        rarity_presence = self.vision.state_presence("rarity_section")
        if rarity_presence is None:
            self._fail("无法读取详细筛选弹窗中的稀有度区域", "rarity_scroll")
        for _ in range(Constants.RARITY_SCROLL_MAX_ATTEMPTS):
            if rarity_presence is True:
                break
            self._check_cancelled(stop_event)
            if not self.input.scroll_down("rarity_filter"):
                self._fail("详细筛选弹窗滚动失败", "rarity_scroll")
            self._wait_interruptibly(stop_event)
            rarity_presence = self.vision.state_presence("rarity_section")
            if rarity_presence is None:
                self._fail("滚动后无法读取详细筛选弹窗中的稀有度区域", "rarity_scroll")
        if rarity_presence is not True:
            self._fail("滚动达到上限仍未识别到稀有度区域", "rarity_scroll")

        self._click("select_rarity", stop_event, rarity)
        self._wait_for_exact_rarity(rarity, stop_event)
        self._click("close_filter", stop_event)
        self._wait_for_state("filter_enabled", stop_event)

        self._last_state = "configuring_sort"
        self._click("open_sort_menu", stop_event)
        self._wait_for_state("sort_menu", stop_event)
        self._click("select_owned_quantity", stop_event)
        self._wait_for_state("sort_summary_owned_quantity", stop_event)
        self._ensure_descending(stop_event)

    def _ensure_descending(self, stop_event: Event) -> None:
        """Use only the top summary text to establish the sort direction."""
        for attempt in range(Constants.SORT_DIRECTION_MAX_ATTEMPTS + 1):
            self._check_cancelled(stop_event)
            direction = self.vision.read_sort_direction()
            if direction is SortDirection.DESCENDING:
                self._last_state = "list_descending"
                return
            if direction is not SortDirection.ASCENDING:
                self._fail("顶部摘要未明确显示升序或降序", "sort_direction")
            if attempt == Constants.SORT_DIRECTION_MAX_ATTEMPTS:
                break

            # The supplied screenshot establishes that this control is directly
            # left of the rightmost white square.  The desktop adapter derives
            # its click point from that square rather than a screen coordinate.
            self._click("sort_direction_toggle", stop_event)
            self._wait_interruptibly(stop_event)

        self._fail("切换后顶部摘要仍未明确显示降序", "sort_direction")

    def _wait_for_exact_rarity(self, rarity: str, stop_event: Event) -> None:
        self._last_state = "rarity_selection_gate"
        for _ in range(self.wait_attempts):
            self._check_cancelled(stop_event)
            selected = self.vision.selected_rarities()
            if selected == {rarity}:
                return
            self._wait_interruptibly(stop_event)
        self._fail(
            f"稀有度筛选必须且只能选择 {rarity}",
            self._last_state,
        )

    def _verify_ready_list(self, stop_event: Event) -> None:
        self._last_state = "verifying_list"
        self._check_cancelled(stop_event)
        if not self.vision.has_state("filter_enabled"):
            self._fail("返回列表后未确认筛选已开启", self._last_state)
        if not self.vision.has_state("sort_summary_owned_quantity"):
            self._fail("返回列表后顶部摘要未确认按拥有数量排序", self._last_state)
        direction = self.vision.read_sort_direction()
        if direction is not SortDirection.DESCENDING:
            self._fail("返回列表后顶部摘要未确认拥有数量降序", self._last_state)

    def _convert_one_round(self, stop_event: Event) -> None:
        self._last_state = "opening_first_card"
        self._click("first_card", stop_event)
        self._wait_for_state("card_details", stop_event)
        self._click("open_copy_selection", stop_event)
        self._wait_for_state("copy_selection", stop_event)

        self._last_state = "scrolling_past_foil_cards"
        for scroll_number in range(1, Constants.COPY_SELECTION_SCROLLS + 1):
            self._check_cancelled(stop_event)
            if not self.input.scroll_down("copy_selection"):
                self._fail(f"副本选择页第 {scroll_number} 次向下滚动失败", self._last_state)
            self.logger(
                f"[卡片转换] 副本选择页已完成 {scroll_number}/{Constants.COPY_SELECTION_SCROLLS} 次向下滚动"
            )

        # Coordinates are allowed only after a fresh page/template check and
        # calibrated window-aspect validation.  This deliberately happens
        # after the five scrolls because that is the geometry being clicked.
        self._last_state = "copy_grid_gate"
        if not self.vision.copy_grid_ready():
            self._fail("副本选择页或窗口尺寸不符合 6x5 坐标网格校准", self._last_state)

        self._last_state = "selecting_copies"
        for index in range(Constants.COPIES_PER_ROUND):
            self._check_cancelled(stop_event)
            if not self.input.click_copy(index):
                self._fail(f"第 {index + 1} 张普通卡勾选失败", self._last_state)

        # The 30 card centers are deterministic for the validated grid.  A
        # single fresh count here is the destructive-action gate; per-card
        # template detection is intentionally avoided for speed and stability.
        selected_count = self.vision.selected_copy_count()
        if selected_count != Constants.COPIES_PER_ROUND:
            self._fail(
                f"转换前必须确认恰好选择 30 张，当前识别结果为 {selected_count}",
                "selected_count_gate",
            )

        self._last_state = "opening_confirmation"
        self._click("convert_selected", stop_event)
        self._wait_for_state("conversion_confirmation", stop_event)
        if self.vision.confirmation_quantity() != Constants.COPIES_PER_ROUND:
            self._fail("确认页未明确显示转换数量 30", "confirmation_quantity_gate")

        self._last_state = "confirming_conversion"
        self._click("confirm_conversion", stop_event)
        self._wait_for_conversion_success(stop_event)

        # A round becomes successful as soon as the success page is positively
        # identified.  Failure to leave it blocks the next round but does not
        # erase the completed conversion.
        self._last_state = "conversion_success"

    def _leave_success_page(self, stop_event: Event) -> None:
        self._click("leave_success_page", stop_event)
        # The list summary can remain visible underneath an overlay.  Prove
        # that the success page is gone before accepting those list anchors;
        # otherwise the next relative first-card click could hit the overlay.
        self._wait_for_state_absent("conversion_success", stop_event)
        self._return_to_list(stop_event)

    def _wait_for_conversion_success(self, stop_event: Event) -> None:
        """Handle the optional glossy-card warning without guessing a click.

        The warning was confirmed on the live Chinese client.  A conversion
        can also go straight to the success result, so the later success state
        has priority when both templates happen to match.  Unknown detector
        results never count as an absent warning and therefore never authorize
        clicking its destructive continuation button.
        """
        self._last_state = "conversion_outcome"
        for _ in range(self.wait_attempts):
            self._check_cancelled(stop_event)
            success_presence = self.vision.state_presence("conversion_success")
            if success_presence is True:
                return

            warning_presence = self.vision.state_presence("glossy_warning")
            # A warning match alone is not sufficient when the higher-priority
            # success detector failed.  In that case we cannot prove that the
            # warning still owns input, so clicking its continuation button
            # would be a blind destructive action.  A positively identified
            # success page remains sufficient because it requires no warning
            # action and is the later state in this flow.
            if success_presence is None or warning_presence is None:
                self._fail(
                    "无法确认转换成功页或亮黑字以上卡片警告",
                    "conversion_outcome",
                )
            if warning_presence is True:
                self._last_state = "glossy_warning"
                self._click("accept_glossy_warning", stop_event)
                self._wait_for_state("conversion_success", stop_event)
                return
            self._wait_interruptibly(stop_event)

        self._fail(
            "等待转换成功页或亮黑字以上卡片警告超时",
            "conversion_outcome",
        )

    def _return_to_list(self, stop_event: Event) -> None:
        """Leave the copy-selection page, while allowing a direct list return."""
        self._last_state = "returning_to_list"
        for _ in range(self.wait_attempts):
            self._check_cancelled(stop_event)
            copy_selection_presence = self.vision.state_presence("copy_selection")

            # The live client returns to copy selection after success.  Check
            # this before list anchors because summary text could remain in an
            # underlying layer while the copy-selection page still owns input.
            if copy_selection_presence is True:
                self._click("back_to_list", stop_event)
                self._wait_for_state_absent("copy_selection", stop_event)
                self._wait_for_ready_list(stop_event)
                return

            list_presence = self._ready_list_presence()
            if copy_selection_presence is False and list_presence is True:
                self._verify_ready_list(stop_event)
                return

            if copy_selection_presence is None or list_presence is None:
                self._fail(
                    "成功页关闭后无法确认副本选择页或卡片列表",
                    "returning_to_list",
                )
            self._wait_interruptibly(stop_event)

        self._fail("成功页关闭后等待返回卡片列表超时", "returning_to_list")

    def _wait_for_ready_list(self, stop_event: Event) -> None:
        self._last_state = "waiting_for_list"
        for _ in range(self.wait_attempts):
            self._check_cancelled(stop_event)
            presence = self._ready_list_presence()
            if presence is True:
                self._verify_ready_list(stop_event)
                return
            if presence is None:
                self._fail("返回后无法读取卡片列表摘要", self._last_state)
            self._wait_interruptibly(stop_event)
        self._fail("返回后等待卡片列表摘要超时", self._last_state)

    def _ready_list_presence(self) -> Optional[bool]:
        filter_presence = self.vision.state_presence("filter_enabled")
        sort_presence = self.vision.state_presence("sort_summary_owned_quantity")
        if filter_presence is None or sort_presence is None:
            return None
        if filter_presence is False or sort_presence is False:
            return False
        direction = self.vision.read_sort_direction()
        if direction is None:
            return None
        return direction is SortDirection.DESCENDING

    def _click(self, action: str, stop_event: Event, value: Optional[str] = None) -> None:
        self._check_cancelled(stop_event)
        if not self.input.click(action, value):
            self._fail(f"无法确认并点击控件：{action}", action)
        self._wait_interruptibly(stop_event)

    def _wait_for_state(self, state: str, stop_event: Event) -> None:
        self._last_state = state
        for _ in range(self.wait_attempts):
            self._check_cancelled(stop_event)
            if self.vision.has_state(state):
                return
            self._wait_interruptibly(stop_event)
        self._fail(f"等待界面状态超时：{state}", state)

    def _wait_for_state_absent(self, state: str, stop_event: Event) -> None:
        self._last_state = f"leaving_{state}"
        for _ in range(self.wait_attempts):
            self._check_cancelled(stop_event)
            presence = self.vision.state_presence(state)
            if presence is False:
                return
            self._wait_interruptibly(stop_event)
        self._fail(f"等待界面状态消失超时：{state}", self._last_state)

    def _wait_interruptibly(self, stop_event: Event) -> None:
        if wait_event(stop_event, self.wait_interval):
            raise CardJewelConversionCancelled("用户请求停止")

    @staticmethod
    def _check_cancelled(stop_event: Event) -> None:
        checkpoint()
        if stop_event.is_set():
            raise CardJewelConversionCancelled("用户请求停止")

    def _fail(self, message: str, state: str) -> None:
        self._last_state = state
        raise CardJewelConversionError(message)


@dataclass(frozen=True)
class _TemplateMatch:
    score: float
    left: int
    top: int
    width: int
    height: int

    @property
    def center(self) -> tuple[int, int]:
        return self.left + self.width // 2, self.top + self.height // 2


class DesktopCardJewelAdapter:
    """PyAutoGUI/OpenCV implementation constrained to the exact game window.

    Missing or ambiguous calibration templates cause ``False``/``None`` and
    therefore a safe state-machine stop.  They never fall back to clicking the
    whole desktop blindly.
    """

    def __init__(self, logger: Callable[[str], None] = print):
        self.logger = logger
        self._window = None
        self._last_matches: dict[str, _TemplateMatch] = {}

    def ensure_coordinate_window(self) -> bool:
        return self.ensure_window() and self._coordinate_window_supported()

    def _coordinate_window_supported(self) -> bool:
        """Read geometry only; never request a screenshot or load a template."""
        if not self._refresh_window_bounds():
            return False
        try:
            import pyautogui

            window = self._window
            if (window.width, window.height) != Constants.SELECTION_WINDOW_SIZE:
                self.logger("[卡片转换] 固定坐标仅支持 1099×648 窗口，请调整尺寸后重试")
                return False
            screen_width, screen_height = pyautogui.size()
            return (
                window.isActive
                and 0 <= window.left
                and 0 <= window.top
                and window.left + window.width <= screen_width
                and window.top + window.height <= screen_height
            )
        except Exception as exc:
            self.logger(f"[卡片转换] 固定坐标窗口检查失败：{type(exc).__name__}")
            return False

    def click_pixel(self, point: tuple[int, int]) -> bool:
        if not self._coordinate_window_supported():
            return False
        x, y = point
        if not (0 <= x < self._window.width and 0 <= y < self._window.height):
            return False
        try:
            import pyautogui

            checkpoint()
            pyautogui.click(
                self._window.left + x, self._window.top + y,
                clicks=1, duration=Constants.SELECTION_CLICK_DURATION_SECONDS,
                button="left",
            )
            return True
        except Exception as exc:
            self.logger(f"[卡片转换] 固定位置点击失败：{type(exc).__name__}")
            return False

    def move_selection_cursor(self) -> bool:
        if not self._coordinate_window_supported():
            return False
        try:
            import pyautogui

            x, y = Constants.SELECTION_SCROLL_POINT
            checkpoint()
            pyautogui.moveTo(
                self._window.left + x, self._window.top + y,
                duration=Constants.SELECTION_POINTER_MOVE_SECONDS,
            )
            return True
        except Exception as exc:
            self.logger(f"[卡片转换] 指针移动失败：{type(exc).__name__}")
            return False

    def scroll_selection(self) -> bool:
        if not self._coordinate_window_supported():
            return False
        try:
            import pyautogui

            checkpoint()
            pyautogui.scroll(Constants.COPY_SELECTION_SCROLL_AMOUNT)
            return True
        except Exception as exc:
            self.logger(f"[卡片转换] 固定步骤滚动失败：{type(exc).__name__}")
            return False

    def ready(self) -> bool:
        missing = [
            name
            for name in Constants.TEMPLATE_FILES.values()
            if not (Constants.CARD_CONVERT_IMAGE_DIR / name).is_file()
        ]
        if missing:
            self.logger(
                "[卡片转换] 视觉模板不完整：" + "、".join(sorted(missing))
            )
            return False
        return True

    def ensure_window(self) -> bool:
        try:
            import pygetwindow

            windows = [
                window
                for window in pygetwindow.getWindowsWithTitle(Constants.WINDOW_TITLE)
                if window.title == Constants.WINDOW_TITLE
            ]
            if len(windows) != 1:
                self.logger(f"[卡片转换] 目标窗口数量异常：{len(windows)}")
                return False
            window = windows[0]
            if window.isMinimized:
                checkpoint()
                window.restore()
            if window.width < Constants.MIN_WINDOW_WIDTH or window.height < Constants.MIN_WINDOW_HEIGHT:
                self.logger("[卡片转换] 游戏窗口尺寸过小，无法安全识别")
                return False
            checkpoint()
            window.activate()
            self._window = window
            return True
        except Exception as exc:
            self.logger(f"[卡片转换] 窗口绑定失败：{type(exc).__name__}")
            return False

    def list_expanded(self) -> Optional[bool]:
        expanded = self._match("list_expanded")
        collapsed = self._match("list_collapsed")
        if expanded and not collapsed:
            return True
        if collapsed and not expanded:
            return False
        return None

    def has_state(self, state: str) -> bool:
        return self.state_presence(state) is True

    def state_presence(self, state: str) -> Optional[bool]:
        matches = self._match_all(
            state,
            limit=1,
            region=Constants.STATE_TEMPLATE_REGIONS.get(state),
        )
        if matches is None:
            return None
        return bool(matches)

    def read_sort_direction(self) -> Optional[SortDirection]:
        # The product contract explicitly forbids inferring direction from the
        # menu, button icon, or card counts.  Only the top summary is allowed.
        summary_region = Constants.TOP_SUMMARY_RELATIVE_REGION
        ascending = self._match("sort_ascending", region=summary_region)
        descending = self._match("sort_descending", region=summary_region)
        if ascending and not descending:
            return SortDirection.ASCENDING
        if descending and not ascending:
            return SortDirection.DESCENDING
        if ascending and descending and abs(ascending.score - descending.score) >= 0.04:
            return (
                SortDirection.ASCENDING
                if ascending.score > descending.score
                else SortDirection.DESCENDING
            )
        return None

    def selected_rarities(self) -> Optional[set[str]]:
        selected: set[str] = set()
        for rarity in Constants.VALID_RARITIES:
            state = f"rarity_{rarity.lower()}_selected"
            presence = self.state_presence(state)
            if presence is None:
                return None
            if presence:
                selected.add(rarity)
        return selected

    def copy_grid_ready(self) -> bool:
        if not self._refresh_window_bounds() or not self._copy_grid_geometry_supported():
            return False
        # This performs a fresh screenshot/template match after the fifth
        # scroll, so stale knowledge of the earlier page cannot authorize the
        # normalized coordinate clicks.
        return self.state_presence("copy_selection") is True

    def selected_copy_count(self) -> Optional[int]:
        screenshot = self._screenshot()
        if screenshot is None:
            return None
        matches = self._match_all(
            "selected_copy_marker",
            region=Constants.COPY_SELECTION_MARKER_RELATIVE_REGION,
            screenshot=screenshot,
        )
        if matches is None:
            return None
        return sum(
            1 for match in matches
            if self._match_has_selected_marker_color(screenshot, match)
        )

    def confirmation_quantity(self) -> Optional[int]:
        return (
            Constants.COPIES_PER_ROUND
            if self._match(
                "confirmation_quantity_30",
                region=Constants.CONFIRMATION_QUANTITY_RELATIVE_REGION,
            )
            else None
        )

    def click(self, action: str, value: Optional[str] = None) -> bool:
        if not self._refresh_window_bounds():
            return False
        if action == "select_rarity":
            return self._click_rarity(value)
        if action == "sort_direction_toggle":
            return self._click_sort_direction_control()
        if action == "first_card":
            return self._click_relative(Constants.FIRST_CARD_RELATIVE_POINT)

        template_key = Constants.ACTION_TEMPLATES.get(action)
        if not template_key:
            return False
        match = self._match(template_key)
        if match is None:
            return False
        return self._click_absolute(*match.center)

    def scroll_down(self, area: str) -> bool:
        point = (
            Constants.RARITY_SCROLL_RELATIVE_POINT
            if area == "rarity_filter"
            else Constants.COPY_SCROLL_RELATIVE_POINT
        )
        if not self._refresh_window_bounds():
            return False
        try:
            import pyautogui

            x, y = self._relative_to_absolute(point)
            before = self._screenshot()
            if before is None:
                return False
            checkpoint()
            pyautogui.moveTo(x, y, duration=0.1)
            amount = (
                Constants.RARITY_SCROLL_AMOUNT
                if area == "rarity_filter"
                else Constants.COPY_SELECTION_SCROLL_AMOUNT
            )
            checkpoint()
            pyautogui.scroll(amount)
            render_wait = Event()
            for _ in range(3):
                wait_event(render_wait, 0.15)
                after = self._screenshot()
                if after is not None and self._scroll_region_changed(before, after):
                    return True
            return False
        except Exception as exc:
            self.logger(f"[卡片转换] 滚动失败：{type(exc).__name__}")
            return False

    def click_copy(self, index: int) -> bool:
        if not 0 <= index < Constants.COPIES_PER_ROUND:
            return False
        row, column = divmod(index, Constants.COPY_GRID_COLUMNS)
        column_step = (Constants.COPY_GRID_RIGHT - Constants.COPY_GRID_LEFT) / (
            Constants.COPY_GRID_COLUMNS - 1
        )
        row_step = (Constants.COPY_GRID_BOTTOM - Constants.COPY_GRID_TOP) / (
            Constants.COPY_GRID_ROWS - 1
        )
        return self._click_relative(
            (
                Constants.COPY_GRID_LEFT + column * column_step,
                Constants.COPY_GRID_TOP + row * row_step,
            )
        )

    def _copy_grid_geometry_supported(self) -> bool:
        if self._window is None:
            return False
        reference_ratio = (
            Constants.COPY_GRID_REFERENCE_WIDTH
            / Constants.COPY_GRID_REFERENCE_HEIGHT
        )
        current_ratio = self._window.width / self._window.height
        relative_difference = abs(current_ratio - reference_ratio) / reference_ratio
        if relative_difference > Constants.COPY_GRID_ASPECT_RATIO_TOLERANCE:
            self.logger(
                "[卡片转换] 当前窗口宽高比不符合副本 6x5 网格校准"
            )
            return False
        width_scale = self._window.width / Constants.COPY_GRID_REFERENCE_WIDTH
        height_scale = self._window.height / Constants.COPY_GRID_REFERENCE_HEIGHT
        if not (
            Constants.COPY_GRID_MIN_WINDOW_SCALE
            <= width_scale
            <= Constants.COPY_GRID_MAX_WINDOW_SCALE
            and Constants.COPY_GRID_MIN_WINDOW_SCALE
            <= height_scale
            <= Constants.COPY_GRID_MAX_WINDOW_SCALE
        ):
            self.logger("[卡片转换] 当前窗口尺寸超出副本 6x5 网格校准范围")
            return False
        return Constants.COPY_GRID_COLUMNS * Constants.COPY_GRID_ROWS == Constants.COPIES_PER_ROUND

    def _match_has_selected_marker_color(self, screenshot, match: _TemplateMatch) -> bool:
        if self._window is None:
            return False
        try:
            import cv2
            import numpy as np

            left = match.left - self._window.left
            top = match.top - self._window.top
            right = left + match.width
            bottom = top + match.height
            height, width = screenshot.shape[:2]
            if not (0 <= left < right <= width and 0 <= top < bottom <= height):
                return False
            crop = screenshot[top:bottom, left:right]
            if crop.size == 0:
                return False
            hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            yellow_mask = cv2.inRange(
                hsv,
                np.asarray(Constants.SELECTED_MARKER_YELLOW_HSV_LOWER, dtype=np.uint8),
                np.asarray(Constants.SELECTED_MARKER_YELLOW_HSV_UPPER, dtype=np.uint8),
            )
            yellow_ratio = float(np.count_nonzero(yellow_mask)) / yellow_mask.size
            return yellow_ratio >= Constants.SELECTED_MARKER_MIN_YELLOW_RATIO
        except Exception as exc:
            self.logger(f"[卡片转换] 选中标记颜色校验失败：{type(exc).__name__}")
            return False

    def _click_rarity(self, rarity: Optional[str]) -> bool:
        if rarity not in Constants.RARITY_OFFSETS:
            return False
        anchor = self._match("rarity_section")
        if anchor is None:
            return False
        x_ratio, y_ratio = Constants.RARITY_OFFSETS[rarity]
        return self._click_absolute(
            anchor.left + round(anchor.width * x_ratio),
            anchor.top + round(anchor.height * y_ratio),
        )

    def _click_sort_direction_control(self) -> bool:
        square = self._match(
            "rightmost_white_square",
            region=Constants.SORT_CONTROLS_RELATIVE_REGION,
        )
        if square is None:
            return False
        x = square.left - round(square.width * 0.55)
        y = square.top + square.height // 2
        return self._click_absolute(x, y)

    def _click_relative(self, point: tuple[float, float]) -> bool:
        if not self._refresh_window_bounds():
            return False
        return self._click_absolute(*self._relative_to_absolute(point))

    def _click_absolute(self, x: int, y: int) -> bool:
        if not self._point_in_window(x, y):
            return False
        try:
            import pyautogui

            checkpoint()
            pyautogui.click(x, y, clicks=1, interval=0.15, duration=0.15, button="left")
            return True
        except Exception as exc:
            self.logger(f"[卡片转换] 点击失败：{type(exc).__name__}")
            return False

    def _match(
        self,
        template_key: str,
        region: Optional[tuple[float, float, float, float]] = None,
    ) -> Optional[_TemplateMatch]:
        matches = self._match_all(template_key, limit=1, region=region)
        if not matches:
            return None
        match = matches[0]
        self._last_matches[template_key] = match
        return match

    def _match_all(
        self,
        template_key: str,
        limit: Optional[int] = None,
        region: Optional[tuple[float, float, float, float]] = None,
        screenshot=None,
    ) -> Optional[list[_TemplateMatch]]:
        template_name = Constants.TEMPLATE_FILES.get(template_key)
        if not template_name:
            return None
        template_path = Constants.CARD_CONVERT_IMAGE_DIR / template_name
        if not Path(template_path).is_file():
            self.logger(f"[卡片转换] 缺少视觉模板：{template_name}")
            return None
        if screenshot is None:
            screenshot = self._screenshot()
        if screenshot is None:
            return None

        try:
            import cv2
            import numpy as np

            template = cv2.imread(str(template_path), cv2.IMREAD_COLOR)
            if template is None:
                return None
            screen_left = self._window.left
            screen_top = self._window.top
            if region is not None:
                screenshot, offset_x, offset_y = self._crop_relative_region(
                    screenshot,
                    region,
                )
                if screenshot is None:
                    return None
                screen_left += offset_x
                screen_top += offset_y

            gray_screen = cv2.cvtColor(screenshot, cv2.COLOR_BGR2GRAY)
            original_template = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
            original_height, original_width = original_template.shape[:2]
            candidates = []
            for scale in Constants.TEMPLATE_SCALES:
                width = max(1, round(original_width * scale))
                height = max(1, round(original_height * scale))
                if height > gray_screen.shape[0] or width > gray_screen.shape[1]:
                    continue
                interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
                gray_template = cv2.resize(
                    original_template,
                    (width, height),
                    interpolation=interpolation,
                )
                scores = cv2.matchTemplate(
                    gray_screen,
                    gray_template,
                    cv2.TM_CCOEFF_NORMED,
                )
                ys, xs = np.where(scores >= Constants.TEMPLATE_CONFIDENCE)
                candidates.extend(
                    _TemplateMatch(
                        float(scores[y, x]),
                        screen_left + int(x),
                        screen_top + int(y),
                        width,
                        height,
                    )
                    for y, x in zip(ys, xs)
                )
            candidates.sort(key=lambda item: item.score, reverse=True)
            selected: list[_TemplateMatch] = []
            for candidate in candidates:
                if all(
                    abs(candidate.center[0] - existing.center[0])
                    > min(candidate.width, existing.width) * 0.5
                    or abs(candidate.center[1] - existing.center[1])
                    > min(candidate.height, existing.height) * 0.5
                    for existing in selected
                ):
                    selected.append(candidate)
                    if limit and len(selected) >= limit:
                        break
            return selected
        except Exception as exc:
            self.logger(f"[卡片转换] 模板识别失败：{type(exc).__name__}")
            return None

    @staticmethod
    def _crop_relative_region(screenshot, region):
        left_ratio, top_ratio, right_ratio, bottom_ratio = region
        if not (
            0 <= left_ratio < right_ratio <= 1
            and 0 <= top_ratio < bottom_ratio <= 1
        ):
            return None, 0, 0
        height, width = screenshot.shape[:2]
        left = round(width * left_ratio)
        top = round(height * top_ratio)
        right = round(width * right_ratio)
        bottom = round(height * bottom_ratio)
        crop = screenshot[top:bottom, left:right]
        if crop.size == 0:
            return None, 0, 0
        return crop, left, top

    def _screenshot(self):
        if not self._refresh_window_bounds():
            return None
        try:
            import cv2
            import numpy as np
            import pyautogui

            checkpoint()
            image = pyautogui.screenshot(
                region=(self._window.left, self._window.top, self._window.width, self._window.height)
            )
            return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
        except Exception as exc:
            self.logger(f"[卡片转换] 截图失败：{type(exc).__name__}")
            return None

    @staticmethod
    def _scroll_region_changed(before, after) -> bool:
        try:
            import cv2

            if before.shape != after.shape:
                return False
            height, width = before.shape[:2]
            region_before = before[int(height * 0.25):int(height * 0.85), int(width * 0.1):int(width * 0.9)]
            region_after = after[int(height * 0.25):int(height * 0.85), int(width * 0.1):int(width * 0.9)]
            difference = cv2.absdiff(region_before, region_after)
            return float(difference.mean()) >= 1.5
        except Exception:
            return False

    def _refresh_window_bounds(self) -> bool:
        if self._window is None:
            return self.ensure_window()
        try:
            return (
                self._window.title == Constants.WINDOW_TITLE
                and not self._window.isMinimized
                and self._window.width >= Constants.MIN_WINDOW_WIDTH
                and self._window.height >= Constants.MIN_WINDOW_HEIGHT
            )
        except Exception:
            return False

    def _relative_to_absolute(self, point: tuple[float, float]) -> tuple[int, int]:
        return (
            self._window.left + round(self._window.width * point[0]),
            self._window.top + round(self._window.height * point[1]),
        )

    def _point_in_window(self, x: int, y: int) -> bool:
        return (
            self._window is not None
            and self._window.left <= x < self._window.left + self._window.width
            and self._window.top <= y < self._window.top + self._window.height
        )

