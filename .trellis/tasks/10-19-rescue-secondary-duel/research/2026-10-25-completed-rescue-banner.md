# Rescue-complete banner requires forward input

## Evidence and cause

- User attachment `C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-de101617-03db-4c89-aed0-67160263b708.png`, native2335x1083, shows green `完成救援！` and stars above a dimmed activity with no Next/OK.
- Production `detect_entry(..., rescuing=True)` returns ownerTrue, activity_clearFalse, resultsFalse, summon(575,621), rescue(371,879). The improved undimmed gate correctly refuses the background but has no action for this real forward state. `settle_rescue_results` exhausts44 polls and errors.
- Live Computer Use selected exact game window67854 and captured the same green banner. One explicit banner-center click at logical(274,298) changed it to participants/Next. The banner is interactive, not merely an animation to wait out. No permit or summon action was performed.
- This is category C/D/E: generic result handling omitted an interactive intermediate result state; previous synthetic dim-transition tests always progressed without input. Raising the wait limit alone cannot complete this state.

## Confirmed live continuation

- The game window was partly off-screen; Computer Use capture was821pixels wide and clipped its left portion. A title-bar drag moved it fully visible, yielding1099pixels width without resizing the game. This fixed the manual Next target geometry; earlier unsuccessful Next attempts were not evidence of a disabled game button.
- Parent then clicked the observed participants Next at logical(550,618), saw chest rewards with Next, clicked that Next at(549,614), and positively observed the fully bright, unobstructed activity. No final OK appeared. The permit count stayed7263 throughout; no summon/new duel was started during these manual settlement actions.
- Verified live chain: `completed rescue banner -> participants/Next -> chests/Next -> unobstructed activity`. Do not count this manual chain as verification of the patched automatic worker.

## Required implementation and verification

- Retain unscaled game-only crop of the new native screenshot. Extract a specific banner cue with trustworthy geometry; do not confuse it with `副本出现`/generic success text or normal activity background.
- In the owning rescue settlement context, detect this known result banner before background acceptance and perform only its freshly observed forward click. Continue participants/Next/optional OK until positively unobstructed activity. Bound persistent banner actions and share result budget; support pause/stop and errors without touching resources.
- Keep matching infinite wait, stage-aware summon recovery, ordinary-permit-only spending and variable lower-entry restrictions unchanged. Cover banner at after_duel, entry/summon boundary if reachable, standalone unknown/banner-negative cases and shifted origins.
- Reproduce old failure with native banner + stateful actual after_duel/work. New test must require click to advance (a passive poll never changes state), then participants and last Next directly to activity. Assert no count/summon before all foreground is complete.
- Add banner to X10 multiwork integration. Run prior15modules308tests plus new regressions and independent trellis-check. Separate live manual transition, production offline native recognition and full automatic game execution evidence.
