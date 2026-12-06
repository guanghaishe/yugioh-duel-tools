# Implementation

1. Root: add shared world-selection image detection, native variants, nine-world mapping and pixel regression evidence.
2. Implement worker: replace change_world with observed bounded state transitions; report failed passer return calls without stopping, add behavioral regressions.
3. Root: run focused image/behavior checks, review failure/cancellation/network paths and update spec/task evidence. Preserve unrelated working tree changes; no automatic commit.

Rollback: revert only this task's edits and added templates/tests.

Validation complete: see verification.md. User clarified nonfatal world-return policy; implemented and tested. All 127 distinct relevant tests pass. Changes intentionally left uncommitted alongside pre-existing edits.
