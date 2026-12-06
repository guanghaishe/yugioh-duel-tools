# Verification (2026-11-14)

## World correspondence

| ID | Name | Legacy template | Native/compact menu recognition |
| --- | --- | --- | --- |
| 1 | DM | 01.png | Pass |
| 2 | DSOD | 02.png | Pass |
| 3 | GX | 03.png | Pass |
| 4 | 5Ds | 04.png | Pass |
| 5 | ZEXAL | 05.png | Pass |
| 6 | ARC_V | 06.png | Pass |
| 7 | VRAINS | 07.png | Pass |
| 8 | SEVENS | 08.png | Pass |
| 9 | GO RUSH | 09.png | Pass; missing name mapping added |

All nine accepted matches were checked for row order and origin-aware coordinates against real DM/GX menu captures, independently retained older DM/DSOD screenshots and native GX at scales 0.6/0.75/1.0/1.25/1.5. No matching threshold was lowered. The original 0.6 selected-GX linear-resampling score 0.81926 is below 0.82; area resampling raises it to 0.84647.

## Validation

- 116 behavior/pair tests passed (change_world, passer map phases/alerts, selector retries, map flow, arbitrary world pairs).
- 6 new real-pixel tests passed, including all nine IDs, five scales, missing target/selected logos, missing or ambiguous outline, dimmed/blank/network negatives.
- 3 pre-existing vision tests passed (four HOME/WORLD source images, origin-aware toggle, network foreground).
- 2 additional distinct pre-existing vision tests passed (selector-over-HUD precedence, dimmed selector). Pair/ordinary-map tests were repeated in that run and are not counted twice.
- Compact DM/GX maps were rechecked end to end after compact detection was added to shared map recovery; both remain usable for selector closing after a failed return.
- Total distinct tests: 127. AST and whitespace checks passed on 8 Python files. Scoped git diff whitespace passed. Ruff is not installed.
- Independent reviewer found no confirmed defect and rejected 9 duplicate-ID scenes (one per ID).

## Live scope and limitations

Used Computer Use to inspect the nine-row live menu, click GX from DM, confirm the loaded GX scene and selected border, save two real menu fixtures and close the selector. Left the game on the configured GX world. The new state machine and alerts were validated with mocked input/network, not a complete live passer duel run. No real Feishu notification was sent. Restart the Python assistant to load changes. No rebuild or commit; preserve other pre-existing working tree changes.

## Outcome

A failed return logs target/name/path, each world score or miss, phase and reason. After bounded recovery the passer caller sends one best-effort Feishu alert and continues after ordinary map recovery. A switch failure alone does not stop the task; pre-existing actual map-recovery errors and cancellation retain their own handling.
