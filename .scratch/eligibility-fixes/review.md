# Eligibility fixes: code review (tickets 02 and 03)

Reviewed 2026-12-05: `git diff 882ea1d...ticket/eligibility-fixes-03` (e15747d, 411cc43, 869cce0, 5373829), on two
axes run apart: Standards (CLAUDE.md, GLOSSARY.md, docs/adr, house style, smell baseline) and Spec (tickets 02, 03).

## Standards

No hard violations (no personal data, stored text through `records.py` Formats).

| # | Finding | Fix |
|---|---------|-----|
| s1 | "verify Brazil hiring before applying" written inline twice | Fix: `records.VERIFY_HIRING` |
| s2 | CLI says "Review", the glossary says "Review queue" | Fix |
| s3 | AI quote written in pipeline.py, recognised in eligibility.py; `by_ai` strips the code itself | Fix: `eligibility.ai_quoted`, `by_ai(code, summary)` |
| s4 | `placed_elsewhere` returns a bare tuple | Fix: `Placed` NamedTuple |
| s5 | `fold(x) == "us" and x != "US"` twice | Fix: `_lowercase_us` |
| s6 | `label_only` reads vaguely | Fix: `location_field_only` |
| s7 | recheck relies on dict merge order for "renewed" | Fix: fields set per branch |
| s8 | redundant guard before `eligibility_said` in the CLI | Fix |
| s9 | labels as logic keys (`WAIVABLE`, `AI_SAID_NO`), string keys of the recheck result | Won't fix: same convention as `rescore`; the labels are constants used in one place |
| s10 | `role_tier in ("excluded", "none")` in a third place | Won't fix now: pre-existing pattern |

## Spec

| # | Finding | Fix |
|---|---------|-----|
| p1 | The AI-"no" choice is not recorded in ticket 03; 02 still `claimed` | Fix: Comments and Status on both tickets |
| p2 | 02 goes beyond negation (hedges, conditions, moves to Brazil, office rules); "outside" narrowed | Keep: each prevents a false INELIGIBLE found by probing (ticket 01's lesson); now pinned by tests |
| p3 | recheck also moves stages and logs a timeline event | Keep: a changed verdict must change what the board shows, and the Candidate sees why |
| p4 | False ELIGIBLE: "If hired, you must relocate", "Those hired must relocate", "Relocation … for candidates outside the US", "You are currently based in the United States" | Fix: a condition waives only when it leaves the Candidate out (names Brazil/LATAM as where it doesn't apply) or offers ("if needed"); "you are based in" counts |
| p5 | False INELIGIBLE: "Relocation to Berlin may be required"; "US time zones", "US/EU hours", "a remote US company", "US-headquartered", "candidates based in the US will be paid in USD", "for people located in the US, … 401k" | Fix: hedge read inside the requirement; a place said of hours, the company, pay or perks doesn't place the role; "candidates based in" counts only after a hiring verb |
| p6 | "Remote - US; open worldwide" INELIGIBLE | Fix: a posting that also says it hires anywhere is LIKELY |

## Resolution

All Fix rows done in 6826ffb on `ticket/eligibility-fixes-03`, test-first (every reviewer input is a table test).
Verified: personal-data scan of the diff, full suite on `spec/eligibility-fixes` after both merges.
