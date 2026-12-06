# Live two-battle smoke: direct progress from summon-open to appeared

## Authorization and actual progress

The user explicitly approved two real battles and ordinary permit use. First rescue battle completed automatically, including post-duel result handling and returning to a bright activity page. The worker then opened summon and a level1000 boss appeared. The second battle has not started yet.

The worker stopped with `未确认普通决斗许可申请的使用按钮，请检查许可数量` while the actual screen says `等级1000的副本头目 出现了！`. This is not evidence of insufficient permits.

## Native production evidence

- Read-only capture using the same PIL/ImageGrab/pygetwindow pipeline as the program: `research/screenshots/summon_appeared_runtime_native.png`,1944x1144, desktop origin(439,325).
- Production `detect_entry(...,summoning=True)` positively returns `appeared=Point(1400,1031)`, no support popup/result/matching. Existing appeared template score0.999789 at native patch origin(928,693); no new text template or lower confidence needed.
- `_summon_own_boss` handles appeared only in stage `appeared`, reached after its own Use submission. At stage `permit` it ignores this actual forward success and waits for a now irrelevant intermediate prompt. The game can skip that intermediate step; the reason for the skip is not established.

## Free-summon cause confirmed

Parent manually confirmed the existing appeared prompt once, revealing the active level1000 boss, HP188000/188000 and gold text `出现时不消耗物品`. Permit count remains7263. This was a free summon; no ordinary permit input was required. Accepting the later positive cue supports a real game path, rather than inferring success from a missing dialog.

## Required fix and remaining live quota

- Accept a positively observed appeared continuation after an already submitted summon-open, including in permit stage, and confirm it once. Do not reopen summon or replay any permit input to force the expected intermediate UI.
- Preserve late result recovery, pause fresh-coordinate guards, matching waits and ordinary-resource restrictions. Test direct open->appeared->own page with no Use input and normal open->permit->appeared unchanged, plus late Next between direct stages.
- One real rescue battle has completed. Only one real own-boss battle remains in the user's authorized two-battle smoke. Continue the already spawned boss without another summon; restore GUI total1000 and X10 afterward. No additional real battles beyond that quota.

## Final implementation and live outcome

- Confirmed free-summon branch accepts appeared in permit or appeared stage after submitted open, confirms once and transitions to page. It never forces Use, reopens for a missing intermediate prompt, or repeats confirmation in page stage.
- Six new direct/native/late-result/pause/no-repeat regressions raised suite318->324; independent check passed. Native appeared cue unchanged.
- Parent acknowledged the existing appeared prompt once, restarted with total1 and completed the same own-boss battle. Ordinary permits stayed7263; no additional summon. Both authorized battles are now won. A separate blue result cue was subsequently fixed and its current settlement completed automatically; see owned-raid research. Total1000/X10 restored and idle assistant reloaded.
