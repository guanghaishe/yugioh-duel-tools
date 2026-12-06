"""Calibrated coordinates and optional visual-workflow constants."""

from pathlib import Path


WINDOW_TITLE = "Yu-Gi-Oh! DUEL LINKS"
VALID_RARITIES = ("R", "SR", "UR")
DEFAULT_RARITY = "R"

COPIES_PER_ROUND = 30
COPY_SELECTION_SCROLLS = 5
# Default GUI path: exact window-local pixels, translated by the current
# window origin only. These must never be scaled to a different window size.
SELECTION_WINDOW_SIZE = (1099, 648)
SELECTION_CONVERT_POINT = (549, 624)
SELECTION_SCROLL_POINT = (549, 400)
SELECTION_COLUMN_CENTERS = (413, 468, 522, 576, 630, 684)
SELECTION_ROW_CENTERS = (155, 240, 325, 410, 494)
SELECTION_COPY_POINTS = tuple(
    (x, y) for y in SELECTION_ROW_CENTERS for x in SELECTION_COLUMN_CENTERS
)
SELECTION_ENTRY_WAIT_SECONDS = 0.6
SELECTION_SCROLL_WAIT_SECONDS = 0.12
SELECTION_CLICK_WAIT_SECONDS = 0.04
SELECTION_SUBMIT_WAIT_SECONDS = 0.2
SELECTION_POINTER_MOVE_SECONDS = 0.05
SELECTION_CLICK_DURATION_SECONDS = 0.03
# The rarity controls are near the bottom of the detailed-filter dialog.  Use
# larger wheel steps than the copy page, but keep a bounded detect-after-each-
# scroll loop so a layout change cannot cause unbounded input.
RARITY_SCROLL_MAX_ATTEMPTS = 20
SORT_DIRECTION_MAX_ATTEMPTS = 3
STATE_WAIT_ATTEMPTS = 12
STATE_WAIT_INTERVAL_SECONDS = 0.5

MIN_WINDOW_WIDTH = 640
MIN_WINDOW_HEIGHT = 480
TEMPLATE_CONFIDENCE = 0.82
TEMPLATE_SCALES = (0.80, 0.90, 1.00, 1.10, 1.20)

CARD_CONVERT_IMAGE_DIR = (
    Path(__file__).resolve().parents[1] / "img" / "guofu" / "card_convert"
)

# These templates are deliberately separate from card_trader: that module
# automates a different screen and its similarly named controls are not proof
# that the card-list conversion page is in the expected state.
TEMPLATE_FILES = {
    "expand_control": "expand_control.png",
    "list_collapsed": "list_collapsed.png",
    "list_expanded": "list_expanded.png",
    "filter_button": "filter_button.png",
    "filter_dialog": "filter_dialog.png",
    "filter_reset_button": "filter_reset_button.png",
    "rarity_section": "rarity_section.png",
    "rarity_r_selected": "rarity_r_selected.png",
    "rarity_sr_selected": "rarity_sr_selected.png",
    "rarity_ur_selected": "rarity_ur_selected.png",
    "filter_close_button": "filter_close_button.png",
    "filter_enabled": "filter_enabled.png",
    "sort_field_button": "sort_field_button.png",
    "sort_menu": "sort_menu.png",
    "sort_owned_quantity": "sort_owned_quantity.png",
    "sort_summary_owned_quantity": "sort_summary_owned_quantity.png",
    "sort_ascending": "sort_ascending.png",
    "sort_descending": "sort_descending.png",
    "rightmost_white_square": "rightmost_white_square.png",
    "card_details": "card_details.png",
    "open_copy_selection_button": "open_copy_selection_button.png",
    "copy_selection": "copy_selection.png",
    "selected_copy_marker": "selected_copy_marker.png",
    "convert_selected_button": "convert_selected_button.png",
    "conversion_confirmation": "conversion_confirmation.png",
    "confirmation_quantity_30": "confirmation_quantity_30.png",
    "confirm_conversion_button": "confirm_conversion_button.png",
    "glossy_warning": "glossy_warning.png",
    "glossy_warning_continue_button": "glossy_warning_continue_button.png",
    "conversion_success": "conversion_success.png",
    "success_continue_button": "success_continue_button.png",
    "copy_selection_back_button": "copy_selection_back_button.png",
}

# Template-backed clicks.  The destructive conversion confirmation is never
# issued from a bare absolute coordinate.
ACTION_TEMPLATES = {
    "expand_list_controls": "expand_control",
    "open_filter": "filter_button",
    "reset_filter": "filter_reset_button",
    "close_filter": "filter_close_button",
    "open_sort_menu": "sort_field_button",
    "select_owned_quantity": "sort_owned_quantity",
    "open_copy_selection": "open_copy_selection_button",
    "convert_selected": "convert_selected_button",
    "confirm_conversion": "confirm_conversion_button",
    "accept_glossy_warning": "glossy_warning_continue_button",
    "leave_success_page": "success_continue_button",
    "back_to_list": "copy_selection_back_button",
}

# Offsets are normalized against the matched rarity-section template.  The
# supplied screenshot establishes this layout: UR/SR on the first row and R/N
# on the second row.  Only R/SR/UR are exposed by the feature.
RARITY_OFFSETS = {
    "UR": (0.07, 0.47),
    "SR": (0.70, 0.47),
    "R": (0.07, 0.82),
}

# Relative target inside the card grid after the list state has been verified.
FIRST_CARD_RELATIVE_POINT = (0.12, 0.39)

# Mouse positions used only after the surrounding state is positively
# identified.  They are relative to the current Duel Links window.
RARITY_SCROLL_RELATIVE_POINT = (0.50, 0.62)
COPY_SCROLL_RELATIVE_POINT = (0.50, 0.62)

# Candidate card centers in the post-scroll ordinary-card grid.  Live
# calibration at a 1099x648 game window established six columns and five full
# rows.  These are window-relative ratios, not desktop-absolute coordinates;
# the adapter scales them only after freshly validating the page and aspect
# ratio.  The state machine still verifies exactly 30 selected markers before
# enabling conversion.
COPY_GRID_REFERENCE_WIDTH = 1099
COPY_GRID_REFERENCE_HEIGHT = 648
COPY_GRID_ASPECT_RATIO_TOLERANCE = 0.03
COPY_GRID_MIN_WINDOW_SCALE = 0.80
COPY_GRID_MAX_WINDOW_SCALE = 1.20
COPY_GRID_COLUMNS = 6
COPY_GRID_ROWS = 5
COPY_GRID_LEFT = 0.376
COPY_GRID_TOP = 0.238
COPY_GRID_RIGHT = 0.622
COPY_GRID_BOTTOM = 0.762

# Visual gates that could otherwise match identical text or icons elsewhere in
# the window are constrained to their owning UI region.  Most importantly,
# sort direction is valid only when read from the top summary; a matching word
# inside the sort menu must never authorize a conversion.
TOP_SUMMARY_RELATIVE_REGION = (0.04, 0.02, 0.96, 0.25)
SORT_CONTROLS_RELATIVE_REGION = (0.55, 0.12, 0.98, 0.48)
# Limit selected-marker matching to the calibrated 6x5 card rectangle.  A
# whole-window match could count unrelated yellow check marks elsewhere in the
# conversion UI and incorrectly authorize the destructive confirmation.
COPY_SELECTION_MARKER_RELATIVE_REGION = (0.34, 0.20, 0.66, 0.82)
CONFIRMATION_QUANTITY_RELATIVE_REGION = (0.20, 0.20, 0.80, 0.80)

# A selected-marker template candidate must also contain enough yellow pixels.
# OpenCV hue is 0..179; these bounds cover the gold/yellow check mark while
# excluding gray template lookalikes.  Shape and duplicate suppression remain
# handled by template matching before this color gate.
SELECTED_MARKER_YELLOW_HSV_LOWER = (15, 100, 120)
SELECTED_MARKER_YELLOW_HSV_UPPER = (45, 255, 255)
SELECTED_MARKER_MIN_YELLOW_RATIO = 0.05

STATE_TEMPLATE_REGIONS = {
    "filter_enabled": TOP_SUMMARY_RELATIVE_REGION,
    "sort_summary_owned_quantity": TOP_SUMMARY_RELATIVE_REGION,
    "sort_ascending": TOP_SUMMARY_RELATIVE_REGION,
    "sort_descending": TOP_SUMMARY_RELATIVE_REGION,
    "selected_copy_marker": COPY_SELECTION_MARKER_RELATIVE_REGION,
    "confirmation_quantity_30": CONFIRMATION_QUANTITY_RELATIVE_REGION,
}

RARITY_SCROLL_AMOUNT = -18
COPY_SELECTION_SCROLL_AMOUNT = -5

