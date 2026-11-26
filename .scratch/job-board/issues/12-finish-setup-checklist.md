# 12: Finish setup checklist

**What to build:** A new Candidate sees a Finish setup checklist on the board. Each item has a link to fix it:
- profile present;
- Application answers missing;
- AI option working;
- browser automation;
- schedule installed;
- email monitor (optional).

It uses the same checks as `gmj doctor` and disappears once every required item passes. See spec: Job board (Finish
setup checklist).

**Blocked by:** 10 (Preferences page), 11 (Edit application answers)

**Status:** resolved

- [x] Checklist states match `gmj doctor` for the same workspace
- [x] Each failing item links to where it can be fixed
- [x] The checklist is hidden when every required item passes

## Comments

- Implemented in ticket commit 4689109; merged into `spec/job-board` in merge commit 28bdc53.
