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

**Status:** ready-for-agent

- [ ] Checklist states match `gmj doctor` for the same workspace
- [ ] Each failing item links to where it can be fixed
- [ ] The checklist is hidden when every required item passes
