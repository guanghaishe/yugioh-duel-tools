# Owned-boss victory uses a blue completed-raid banner

- User authorized two real battles. Both battles have now been won: first rescue completed settlement automatically; after the free-summon branch was fixed, the existing level1000 own boss was entered and won automatically. Do not start a third battle or another summon.
- Second settlement is currently on blue `完成讨伐！`, analogous to green `完成救援！` but different specific text. The green cue correctly does not match it, leaving ownerTrue/activity_clearFalse/resultsFalse and a timeout. Add the actual blue forward result cue rather than relaxing unknown-input safety.
- Native runtime frame from the production read-only capture pipeline: `research/screenshots/raid_completed_runtime_native.png`,1944x1144, desktop origin(439,325). No click or resource consumption during capture.
- Add a distinct owned-raid-complete specific cue/action in the same foreground result helper before background Next, sharing existing budgets/generation guards. Preserve green cue and distinct false-positive negatives. Both are optional interactive pages; no mandatory count or final OK.
- Reproduce click-required blue->participants/Next->chests/Next->optional pointsOK->clear. Include own battle case in X10 multiwork regression; no further real battles to validate.
- Parent will finish the second battle's existing settlement after review, using only recognized result controls. Remaining authorization is settlement only; two-battle quota exhausted. Restore X10/1000 and idle GUI afterward.

## Final fix and real settlement verification

- Added specific completed_raid_banner.png crop(745,464,1218,572),473x108, highest score1.0. Blue versus green score0.746928 remains below0.9; other negatives<=0.269. Production native first accepted center is(1419,842) at origin(439,325), within the cue and1pixel from best score center(1420,843).
- Both cues feed the existing same-frame result helper before Next, preserving budgets and generation guards. Two actual owned work/after_duel tests cover optional OK/noOK; X10 combination now requires2green+10blue clicks before all following results/counters.
- Old code failed the click-required blue scene after44 passive polls. Independent final326tests/16modules,4compile and targeted whitespace checks passed without further code findings.
- Parent confirmed old GUI worker was idle/stopped, freshly observed blue, then executed only the reviewed existing settlement helper with an initial blue-kind guard. It processed5 result actions, returned activity_clearTrue/successTrue, and called no battle/summon function. A fresh UI snapshot showed unobstructed activity, totaldefeats277 and permits7263. No third battle or new spawn.
- Restored total1000/X10, closed/reloaded GUI to carry all code changes; final idle window920084, empty startupstderr. The two-battle authorization is fully used; no task running. First rescue and second own battle both won, with intervention/fixes between runs explicitly disclosed in verification.md.

## Prevention analysis

The missing branches were E/C/D: optional free summon was modeled as mandatory permit, and own-boss results were assumed to reuse rescue text. Existing mocks covered only one result family and advanced some transition states without input. Native click-required fixtures plus the X10 two-family regression now encode the actual paths; rescue-rotation and quality specs record both variants. No generic tap fallback or loosened threshold was introduced.
