# 修复路人清理后返回世界并核对全部模板

## Goal

TBD.

## Requirements

- TBD

## Acceptance Criteria

- [ ] TBD

## Notes

- Keep `prd.md` focused on requirements, constraints, and acceptance criteria.
- Lightweight tasks can remain PRD-only.
- For complex tasks, add `design.md` for technical design and `implement.md` for execution planning before `task.py start`.
# Return to the configured world

User authorization: diagnose failure, then explicit request to fix, log misses and verify every world's template/ID. User approved task creation.

## Acceptance
- All nine menu worlds have the correct numeric ID/name and readable image templates.
- Selected and unselected GX and the other visible worlds are recognized at supported scales; missing/ambiguous targets are never clicked.
- Returning after passer cleanup waits for the selector, retries bounded transient misses, and verifies the selected world before logging return success; failed returns do not stop subsequent work (user clarification).
- Failures log target ID/name, observation, image scores and retry progress; exhaustion logs and sends one best-effort Feishu alert, then resumes after ordinary map recovery.
- Preserve network recovery and cooperative cancellation, existing unrelated edits and GUI settings.
- Validate with real menu fixtures, behavioral regression tests and available live menu inspection; report limits honestly.
