# 07: "I'll apply myself" for a Blocked Job or one whose Cover letter is a draft; Undo is the only way back

**What to build:**
- **The gap (from the code review):** a Blocked Job, or one whose Cover letter is a draft, already sits in Needs you,
  so it can't be dragged there to become Manual ("I'll apply on the employer's site myself").
- **The button:** "I'll apply myself" on the open row and in the detail window, only for those rows. It makes the
  Job Manual, keeping where it was, and the corner notice offers Undo. No confirmation: Undo puts it back.
- **Undo only (the Candidate's decision, 2026-12-12):** a Job the Candidate held in Review, took as Manual or rescued
  from Low fit goes back where it was only through the notice's Undo, never by a later drag (which brought back old
  notes into stages the agent sets). A Job closed as Not interested or Expired can still be moved back from Closed
  at any time. A put back offers no Undo of its own.

**Seams:** 1 (the board's JSON interface: the row's `apply_yourself`, the request, Undo as `{"card", "undo": true}`);
3 (browser: the button, then Undo from the notice).

**Blocked by:** 04, 05

**Status:** resolved

- [x] Rows in Needs you that aren't Manual carry `apply_yourself`; the request makes them Manual, refused elsewhere
- [x] Undo is its own request; a drag back to where a Job came from is refused unless it is in Closed
- [x] Browser test: the button, then Undo
- [x] Design check done

## Comments

- **The button.** A row in Needs you that isn't Manual carries `apply_yourself` (`moves.can_apply_yourself`). The
  button posts `{"card", "apply_yourself": true}` to `/api/move`, and `Actions.place(uid, "manual")` keeps where the
  Job was. The notice reads "<company> is yours to apply to on the employer's site", with Undo. Elsewhere the request
  is refused: Move to offers Needs you instead.
- **Undo.** Undo is its own request, `{"card", "undo": true}`, which calls `put_back` whatever the stages allow. A
  drag back to where a Job came from is refused unless the Job is in Closed (reopen). A put back (Undo or reopen)
  answers with no `back`, so it offers no Undo of its own. Before this, the Undo of a reopen would have sent the Job
  to its older origin instead of back to Closed.
- **Releasing a hold** (Review → Qualified) is now Undo only, as the Candidate chose. A held Job can still go to
  Needs you or Closed.
- **The timeline** names Blocked when a Job is put back there (it used to say Needs you).
- **Design check:** done in light and dark, at 1366 and 390 wide, on the row, the detail and the notice. Suite: 1165
  passed. One Claude Code timeout test failed under parallel load and passes alone; it's unrelated.
