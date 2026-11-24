# 06: Updates by dragging

**What to build:** The Candidate drags cards to record what happened. Allowed moves:
- between Submitted, In process, Offer and Closed;
- Unconfirmed → Submitted, with typed evidence;
- Manual → Submitted, with typed evidence ("I applied myself on their site");
- any before-submitting column → Closed as "not interested".

Every other move is refused with a plain reason. Every change appears in the timeline and in the CLI. See spec: Job
board (Updates).

**Blocked by:** 01 (Shared actions), 03 (Read-only Kanban)

**Status:** ready-for-agent

- [ ] Allowed moves succeed and are visible in the CLI and the reports afterwards
- [ ] Moving into Submitted without evidence is refused; with evidence, the evidence is stored as confirmed by the Candidate
- [ ] Moves into agent-managed columns are refused with a reason
- [ ] A real-browser smoke test opens the board, sees the columns, drags a card from Submitted to In process and sees it move
