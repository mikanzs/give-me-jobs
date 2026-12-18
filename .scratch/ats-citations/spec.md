# Spec: ATS match citations — credit the AI's ratings however it writes a citation, and redo the matches it lost

Status: ready-for-agent
Order: independent of cv-import (PR #3) and the years fix (PR #4). One implementer.

## Problem Statement

The Candidate sees an ATS match of **0%, up to 100%** on a Job they fit well: a Senior Product Manager posting (found
on Himalayas) shows every requirement as "unknown", none met, none even "not met".

The AI did rate the Job sensibly. Repeating the rating call for that Job (2026-12-16) returned met and partly met
ratings, each citing the CV's bullets and languages. But it wrote every citation the way the CV is shown to it, inside
square brackets
(`[c1_r1_b4]`, `[language:English]`), while the ATS match only accepts the bare reference (`c1_r1_b4`). The guard that
keeps credit to what the CV holds ("a reference the CV doesn't hold, or credit with no reference, earns nothing")
then turned every rating into "unknown".

It happens only sometimes, as it depends on how the AI writes its answer. Nothing tells the Candidate the number is wrong: "up to 100%" reads like a strong Job with missing evidence, and the
Job's tailoring decision, the board's ATS colour and the daily report all follow the 0%.

A match stored this way also stays wrong: the scores are worked out again only when the Fact bank, master CV,
Application answers or Preferences change, and none of them did.

## Solution

- **A citation counts however the AI wraps it.** Square brackets, quotes and spaces around a reference are dropped
  before it is checked. The guard still checks every reference against what the CV holds, so a reference the CV
  doesn't hold still earns nothing.
- **The AI is asked plainly.** The rating instructions say to cite each reference as written inside the square
  brackets, without them.
- **Matches the bug spoiled are redone.** The way the ATS match reads ratings becomes one of the inputs a stored match
  records. A match stored before this change is out of date, so the next Run (or `gmj rescore`) works it out again,
  and `gmj show` says why the score is out of date.

## User Stories

1. As the Candidate, I want the AI's rating of my CV to count when it cites my bullets in square brackets, so that my
   ATS match shows what my CV covers.
2. As the Candidate, I want a citation counted whether it is written `c1_r1_b4`, `[c1_r1_b4]` or `"c1_r1_b4"`, so
   that my number doesn't depend on how the AI writes its answer.
3. As the Candidate, I want a citation of a language, education entry or certification counted with or without
   brackets (`[language:English]`), so that a required language I have isn't shown as unknown.
4. As the Candidate, I want a citation of something my CV doesn't hold still to earn nothing, brackets or not, so that
   the ATS match never credits what my CV doesn't show.
5. As the Candidate, I want credit claimed with no citation still to earn nothing, so that the guard stays as strict
   as before.
6. As the Candidate, I want ratings the AI writes correctly to count exactly as they do today, so that this fix
   changes no correct number (a reference the AI cites twice is now listed once as evidence; the number is the same).
7. As the Candidate, I want the Jobs whose match was spoiled this way worked out again on the next Run without my
   doing anything, so that a 0% that was never real goes away.
8. As the Candidate, I want `gmj show` to say why such a Job's score is out of date, so that a changing number is
   never a surprise.
9. As the Candidate, I want `gmj rescore` to redo them at once when I ask, so that I don't have to wait for the next
   Run.
10. As the Candidate, I want a Job's requirement analysis reused when its match is redone, so that fixing this costs
    one rating call per CV the Job is matched on (the master CV, and its Tailored CV when it has one), with no
    extraction.
11. As the Candidate, I want a Job I have applied to or closed to keep the match it had then, so that my history
    isn't rewritten.
12. As the Candidate, I want the Tailored CV's "after" value read the same way, so that before → after compares like
    with like.
13. As the Candidate, I want the tailoring decision, the board's ATS colour and the daily report to follow the redone
    match, so that every view agrees with the number.
14. As the Candidate, I want the AI asked to cite references without brackets, so that the answer is right the first
    time more often.
15. As the Candidate using no AI, I want the rough estimate unchanged, so that it keeps working without any AI.

## Implementation Decisions

- **One reader for a citation:** the ATS match's rating step normalises each cited reference (drops surrounding
  square brackets, quotes, backticks and spaces, nested or not) before the guard checks it against the CV's
  references. The guard itself is unchanged: unknown when a reference isn't held, or when credit comes with no
  reference. The evidence stored is the normalised reference, each once, so the board and `gmj show` find its text as
  today and never list a bullet twice.
- **The rating instructions** say to cite each reference exactly as written inside the square brackets, without the
  brackets. The CV's layout for the AI is unchanged.
- **The Tailored CV's rating** goes through the same rating step, so it gets the same fix with no separate change.
- **A version of the ATS match's reading** joins the ATS inputs freshness records (beside the Fact bank, master CV and
  Application answers fingerprints): a constant, raised with this change. A stored AI match recording another
  version, or none, is out of date and is redone with the Fit score inputs left alone, by the next Run, `gmj rescore`,
  and `gmj rescore <job>` alike (the command `gmj show` suggests). A rough estimate never reads the AI's ratings, so the
  version isn't one of its inputs. It is worded for the Candidate as "the way the ATS match is worked out" wherever
  freshness names what changed, so the sentence reads "worked out before … the way the ATS match is worked out
  changed"; it isn't said on a Job that keeps its scores (applied, closed, filtered out), as it is no change of the
  Candidate's. While the AI is away, or stops answering half-way, the AI match stays as it is, out of date, and
  `gmj rescore` and the daily report list it as still to be worked out again. When the AI answers but finds no
  requirement to quote (the posting's text changed), the match it then gives is stored, as a Run's evaluation
  stores it, and isn't tried again.
- **Redoing reuses the stored requirement analysis** (kept by the posting's text), so only the rating is asked again.
- **No change** to the formula, the tier, the rough estimate or the system (ATS model) part of the match.

## Testing Decisions

- **Seam: a Job evaluated in a Run with the fake AI**, through the existing `estimate` / `ratings` helpers that the ATS
  match tests use (prior art: the test of credit needing evidence from the Fact bank, with its 27%, up to 82%). Tests
  assert the stored match (ratings, percent, up_to), as the Candidate reads it.
- Cases:
  - the Acme AI ratings written with bracketed citations give the same match as the bare ones;
  - a bracketed citation of a language counts;
  - a bracketed citation the CV doesn't hold, and credit with no citation, stay unknown;
  - a match stored with the previous version is out of date, and `gmj rescore` redoes its rating with the stored
    requirement analysis (the fake AI is asked one rating, no extraction), while an applied Job keeps its match.
- The fictional example candidate only. Nothing reads `profile/`.

## Out of Scope

- Finding a Job's applicant tracking system earlier for boards that hide it (Himalayas and RemoteOK link to their own
  pages, and Himalayas refuses automated page reads). The ATS never changes the percent. The way to know it early is
  watching the company's own board, a Preferences change for the Candidate (GitHub #6 looks it up automatically).
  Whether a Himalayas copy of a watched company's Job merges with it (Himalayas may prefix the title with the
  employer's group name) can be specced separately.
- Showing on the board that a match had every requirement unknown because of the AI's answer, rather than the CV.
- Any change to how requirements are extracted.

## Further Notes

- Found while investigating the Candidate's question about a 0% match (2026-12-16); the repeated rating call is the
  evidence that the ratings themselves were sound.
- The Candidate's hard rules still bind: only what the CV shows earns credit; nothing is added to the Fact bank.
- Update the ATS match section of the README if it describes the citation guard.
