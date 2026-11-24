# 01: Shared actions for the board and the CLI (groundwork)

**What to build:** The actions that today live only inside CLI commands move into the agent core, and the CLI calls
them. The board will reuse the same operations, so the two can never disagree. The actions are:
- recording a status change;
- confirming a submission with evidence (including one the Candidate made themselves);
- answering a Pending question, with optional reuse;
- dismissing a Job as "not interested".

The tracker also tolerates two writers at once (a scheduled Run and the board) without failing on a lock. See spec:
Job board (Updates, Pending questions, Concurrency).

**Blocked by:** foundation 03 (Git repository with commit guard)

**Status:** ready-for-agent

- [ ] Each action is an operation of the agent core; the CLI commands keep their current behaviour and output while calling them
- [ ] Confirming a submission stores the evidence as confirmation evidence marked as confirmed by the Candidate, and creates the Application when none exists
- [ ] Dismissing moves a Job to Closed with reason "not interested" and records a timeline event
- [ ] Two concurrent writers don't fail with a database lock (write-ahead logging plus short retries)
