# Visible rescue section ownership — 2026-10-22

## Source and crop provenance

- User attachment: `C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-4e0ad942-0e2f-474a-80f9-52f0ae611b63.png`, 2506 × 1091 pixels.
- Retained native game-only fixture: `yugioh_auto_duel/tests/fixtures/rescue_visible_section_native.png`, crop `(0, 0, 1411, 1091)`, RGB, no rescaling. The assistant GUI and unrelated desktop at the right are excluded.
- New heading template: `rescue_section_header.png`, attachment crop `(169, 964, 237, 998)`, 68 × 34 pixels, showing the rescue section title.
- New description template: `rescue_section_description.png`, attachment crop `(510, 976, 727, 998)`, 217 × 22 pixels, showing the rescue-specific explanatory line.
- Neither template contains the lower extra duel entry or its name/state. No live screenshot or OS input was performed.

## Root cause and measured matches

The ordinary entry is visible, but the old `救援决斗` ownership button is below the visible section. OpenCV `TM_CCOEFF_NORMED` over the retained native fixture gives:

| Feature | Top-left | Grayscale score | Color score |
| --- | --- | --- | --- |
| Old rescue ownership button, 89 × 27 | (506, 973), false best match | 0.57999599 | 0.53127640 |
| Ordinary duel label, 47 × 29 | (427, 677) | 0.98577106 | 0.98437935 |
| Rescue heading, 68 × 34 | (169, 964) | 0.99999928 | 0.99999958 |
| Rescue description, 217 × 22 | (510, 976) | 0.99999970 | 1.00000000 |

The existing 0.9 confidence is retained. The new templates are exact crops of this attachment; these scores demonstrate native fixture recognition, not broader layout coverage.

## Ownership and geometry

- The legacy visible-button owner path is unchanged.
- If that button is absent, require both the section heading and description. Search the description only within `(heading.left + 320, heading.top - 4, heading.left + 590, heading.top + 42)`, clipped to the frame. A single feature, reversed placement, or a description outside the aligned band does not authorize rescue ownership.
- For this owner type, search the ordinary entry only within `(heading.left + 180, heading.top - 320, heading.left + 380, heading.top - 230)`. On this fixture the crop is `(349, 644, 549, 734)`, excluding the extra entry at approximately y=781.
- The native ordinary center is `(450, 691)`; the existing authorized single lower probe is therefore `(450, 781)`. With desktop origin `(37, 52)`, the observed ordinary point is `(487, 743)`.
- A recognized rescue section with a missing ordinary label remains rescue-owned with `upper=None`; it cannot be misclassified as a ready page. The support-item overlay still blocks all background actions and can retain ownership through the section pair.

## Verification

- Added screenshot regression `test_native_visible_section_confirms_page_without_rescue_button` first. Against the old implementation it failed at `assertTrue(observation.owner)` (1 test, 0.305 s). After the detector fix it passed (1 test, 0.209 s).
- Added state-flow regression using the actual screenshot observation with mocked input; it submits only `(450, 781)` once before accepting dialogue.
- Added negative regressions for single/misaligned features, absent upper with an exact lower shared suffix, and support-overlay priority through the alternative owner.
- Seven related unittest modules passed **121 tests** in 2.129 s: `test_rescue_duel`, `test_special_event_duel`, `test_event_utils`, `test_task_control`, `test_base_duel_popup`, `test_post_duel_results`, `test_gui_pause`.
- Read-only production-locator verification ran in a clean subprocess using actual `pyautogui.locate` and `detect_entry`, without the unittest MagicMock imports. `pyscreeze.GRAYSCALE_DEFAULT` is `True`; native and origin-offset observations match the points above. No capture or click helpers were invoked.
- Three changed Python files passed `py_compile`; target diff and explicit trailing-whitespace checks passed. No configured lint/type-check command was found; Ruff, Flake8, Pylint, mypy, and Pyright are unavailable in the project venv.

Real game progression, disabled extra entries, and other scales/layouts remain unverified. No staging or commits were performed.
