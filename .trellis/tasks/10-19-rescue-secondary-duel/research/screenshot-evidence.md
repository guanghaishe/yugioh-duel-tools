# Offline screenshot evidence

Source: user attachment `C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-62f5b40f-14b3-4fb0-aacb-c12a54527532.png`, 854 x 1081 pixels. No live capture or game input was used for this analysis.

## Existing page anchors

OpenCV `TM_CCOEFF_NORMED`, RGB/BGR image matching with existing assets:

| Existing asset | Native size | Best scale | Score | Top-left | Center |
| --- | --- | --- | --- | --- | --- |
| `event/rescue duel logos/duel.png` | 47 x 29 | 1.0 | 0.9974 | (418, 602) | (441, 616) |
| `event/rescue duel logos/rescue duel.png` | 89 x 27 | 1.0 | 0.9908 | (394, 974) | (438, 987) |
| `event/rescue duel logos/event.png` | 64 x 13 | 0.96 | 0.3580 | (31, 270) | Not a valid match |

Scale search used 0.70 through 1.60 in steps of 0.02. The page's rescue control, rather than generic EVENT, is a useful ownership anchor for entering rescue logic from SpecialEventDuel. Ordinary top and rescue controls must coexist before probing a relative position.

## Approved lower-position probe

The lower entry center is approximately (441, 706), directly below the ordinary entry by 90 native pixels. This is an offline geometric observation, not a runtime detector of lower-button availability.

User explicitly prohibited template, OCR, and pixel/color detection for the lower entry. User approved trying that relative position once and using the existing flow's page transition checks to continue or fall back. Existing upper/page/dialogue/ready template detection remains allowed.

## Checks before implementation

From the inner repository using `../.venv/Scripts/python.exe`:

`python -m unittest tests.test_special_event_duel tests.test_event_utils tests.test_task_control -q` passed 22 tests.

## Verification boundary

The screenshot supports the supplied layout and native asset scale. Other event layouts, a disabled lower entry, and live clicks were not verified. Preserve this limitation in the result rather than claiming live-game success.
