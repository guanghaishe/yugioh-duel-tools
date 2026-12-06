# Map mode regression images

## Event milestone reward, 2026-10-30

`event_reward_native.png` is the game-only visible area `(0, 0, 1255, 1125)`
from the supplied screenshot, excluding the assistant and desktop. The old
gift header scores 0.81657 against this `收取奖励` layout; the existing full OK
button scores 0.97606 at `(365, 686)`, center `(486, 720.5)`.
`map_mode/event_reward.png` is the title-bar crop `(245, 405, 752, 438)`.
Exclude the variable milestone text from matching. Pair the title with its
own undimmed full OK button, reusing `gift_received` recovery and WORLD recheck.
Tests cover 0.6/0.75/1/1.25/1.5 scales, desktop origins, missing or misplaced
controls, dimming, and two confirmations before the map is accepted.

## Interrupted dialogue after network Retry, 2026-10-21

`interrupted_dialogue_native.png` is the game-only crop of the supplied failure
frame. The old dialogue marker scores 1.00000 at `(592, 845)` while the HUD is
unknown. Retry can return to this conversation; it does not imply HOME/WORLD.
The Next triangle crop `(814, 1066, 846, 1115)` pairs with the dialogue name bar
to authorize progression. Tests cover native/scaled pixels, independent feature
rejection, ordinary-duel false positives, and the complete recovery state flow.

## Key pickup gift overlay, 2026-10-19

`key_reward_native.png` is the game-only crop from the user's failure image;
`key_reward_remote.jpg` is the freshly observed game window via Computer Use.
Both show `领取礼物 / 已领取物品` and green gate keys x14. The map is dimmed:
the native stage matches at 1.00000 but HOME/WORLD must stay unknown.
The old native good-text template also matches at 1.00000, so this is a missing
confirmation/recheck transition rather than a reason to lower map thresholds.

`map_mode/gift_received.png` and `gift_good.png` are header/full-button crops
from that native frame. Pixel tests require both controls at a common scale,
check their relative search region and desktop-origin offset, and reject a
button without its title or a title with an unrelated button elsewhere.

## Map mode fixtures

Captured from the running international Duel Links client on 2026-10-16.
`map_home.jpg` and `map_world.jpg` are the remote-view captures. The `_runtime.png`
files are native desktop captures; their black left padding is the off-screen
part of the window. Keep that padding: window width is not a valid UI scale.

The old `common/home.png` scored **0.7805** against native HOME, below the old
0.9 threshold. The old WORLD template scored 0.9768 and the stage anchor scored
0.9999. Mocking these lookups concealed the original failure.

The `common/map_mode/` templates are tight crops from these two pairs. Stage
matching determines UI scale; state matching is restricted to the adjacent
badge. White glyph masks remove the badge's animated background. Require both
an anchor and a mode match, a score margin, and an undimmed stage bar.

Run pixel tests with the project environment, which supplies OpenCV:

```powershell
..\.venv\Scripts\python.exe -m unittest tests.test_map_page_vision -v
```

For explicit manual integration verification, `tests/live_map_startup_probe.py
--live` performs HOME/WORLD navigation, returns to WORLD, and exits after the
first real passer search. It does not run a complete cleanup round.

Phase contract: **WORLD for passer searches; HOME for key searches**. Both
startup and the end of a cleanup round must leave the game on WORLD.

`map_world_selector.png` is the game-only crop from the user's 2026-10-17
failure screenshot. The open selector hides the HUD (stage score 0.443).
Aligned world logos 01/02 score 0.942/1.000 and identify the overlay. An expected
selector scan must use the raw character matcher; a leftover selector at task
startup is dismissed before checking the map mode.

Use `--live --world-selector` on the manual probe to exercise the actual
other-world branch until its first real menu candidate scan, then recover
WORLD. The menu must be positively recognized before its candidates are read.

## Optional advanced-raid duel disk, 2026-10-26

Optional disk fixture: `rescue_duel_disk_native.png` is the unscaled game-only
1382 x 1086 crop of the user's 2351 x 1086 attachment on 2026-10-26. The red
user annotation is retained; the disk-name asset excludes it. Native disk name
is `(299,439,374,464)`, Use label `(445,544,488,566)`, Close center `(424,640)`.
The displayed inventory count is not used by detection. New and prior native
popup fixtures exercise the same disk policy; no live disk consumption occurred.

## Portal replay false completion, 2026-10-18

`portal_reward_false_duel_native.png` and `portal_ready_native.png` are
game-only native captures (1944 x 1144) from a real two-round probe.
The unscoped `duel 03.png` text template matches the reward heading
`决斗评价` at 0.90448 grayscale correlation, above the 0.9 runtime threshold.
That marked round one complete early and left round two clicking the heading
while waiting for a dialogue that never appeared.

Portal button lookup now restricts both ordinary and final-auto templates to
the exact game window's bottom quarter. In the reward fixture, the same tiny
template scores only 0.43604 there; the ready fixture still yields a real
ordinary button. Tests exercise the real `PortalDuel` lookup helpers and
`ClickUtils` region forwarding against these pixels, including capture and
window failures. Run with the outer project `.venv`:

```powershell
..\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_portal*.py" -v
```

## Duelist Road area menu

`duelist_road_area1_lap3_native.png` and `duelist_road_area_menu_native.png`
are unscaled crops of the game portrait from the user's two attachments.
The menu shows Area 2 unlocked, directly above Area 1, and Area 3 locked.
The replay expects the Area 2 click near `(400, 541)` in the menu crop.
Tests vary the capture origin and scale and remove or displace the Area 2
label while keeping the edge of its badge visible.

`duelist_road_area3_unlock_menu.png` is the cropped menu shown after the
first-clear unlock animation. It shows Area 3 on lap 2 and Area 4 unlocked.
The full event logo is outside the crop. The replay locates the Back control
from its visible upper part and checks the Area 3 and Area 4 card positions.

`duelist_road_fragment_notice_native.png` is the game portrait with the
fragment collection notice over Area 3 on lap 3. The replay verifies the
Close button can be clicked during the first-clear transition.

`duelist_road_area4_clipped_above_native.png` shows the initial area list
after manual switching. The header hides Area 4's badge while the bottom of
its card is visible above Area 3. The replay uses the unlocked menu capture
to represent the list after scrolling upward.

The `duelist_road_area4_centered_before_scroll.jpg` and
`duelist_road_area4_centered_after_scroll.jpg` captures show the centered
portrait in a 1092 × 644 game window. The Back template straddles the
left-third boundary. The replay also crops out Back and checks that area
selection still uses the visible card.

`duelist_road_area4_episode3_native.png` shows the story title after a round
in Area 4. `duelist_road_area4_episode3_dialogue.jpg` shows the following
dialogue at the smaller game window size. The replay checks that the title
recognition supplies the scale for the visible fast-forward button.

`duelist_road_future_episode1_native.png` shows the next area's title panel
over a bright sky. The replay checks the cyan outline and yellow episode
subtitle at several window scales.
