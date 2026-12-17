# Spec: CV import — upload a CV on the board, review what was read, keep the newest information

Status: ready-for-agent
Order: after fix #2 (branch fix/years-of-experience-source). One implementer at a time, tickets in number order.
Tracks GitHub issue #1 ("Import a CV (.pdf or .docx) through the Job board").

## Problem Statement

A new Candidate can't finish setup from the Job board. The agent needs a Fact bank (`profile/master_profile.yaml`)
and a master CV (`paths.master_cv`), and today both are made by hand: the CV is copied into `profile/`, and the Fact
bank is written from it outside the board ("Claude Code can make it with you there"). The Finish setup checklist's
Fact bank item can only say what is missing. A Candidate who isn't technical stops there.

When the Candidate's CV changes (a new role, a new certification), the same manual steps happen again, and nothing
keeps the Application answers the CV also states (city, current company and title, language levels, LinkedIn) in
step with it.

## Solution

- **An obvious "Your CV" control.** The board always shows where the Candidate's CV stands and how to upload one:
  in the Finish setup checklist's Fact bank item while setup isn't done, and in a "Your CV" entry reachable from the
  board at any time after. It takes a `.pdf` or `.docx` chosen from the computer.
- **The upload is checked before anything is kept:** only `.pdf` / `.docx`, within the general file limits
  (`checks.GENERAL_LIMITS`, 2.5 MB), it parses (`cv.parse.parse` gives no errors) and it holds text. A refused file
  says why in the Candidate's words and changes nothing. Reading a CV needs a working AI option; without one the
  upload is refused with how to choose one.
- **The AI reads it into a draft.** The CV's text becomes a draft Fact bank and the Application answers it states.
  This runs in the background (it can take minutes); the board shows that it is reading, and the draft when done.
- **A fact check keeps the draft honest.** Anything the CV's own text doesn't hold is left out of the draft and listed
  as left out: titles exactly as written, companies, bullets, numbers, dates, contact details. `verified_equivalents`
  start empty.
- **The Candidate reviews the draft before it is used.** The review shows what was read (contact, roles with dates
  and bullets, education, certifications, languages, skills, product experience start), what was left out, and each
  Application answer it would change (current → new). Two buttons: **Use this** and **Discard**.
  - **Use this** makes it all current at once: the CV becomes the master CV, the draft becomes the Fact bank, and
    the matching Application answers are set. The readability check (the one `gmj cv check` reads) is shown next.
  - **Discard** removes the upload and the draft; nothing else changes.
- **The newest information wins.** An import sets the Application answers its CV states. An answer the Candidate
  edits afterwards (in Application answers) stays until the next import. Sensitive answers are never taken from a CV.
- **Only the latest CV is kept.** Using a new CV replaces the old file; there are no backups.
- **Uploading again asks first.** When the Candidate already has a CV or a Fact bank, choosing a file asks before
  uploading: "Replace your CV? Once you use the new one, your current CV, your Fact bank and the Application answers
  your CV states will be overwritten." with [Replace] and [Keep current].
- **After an import**, freshness sees the new master CV and Fact bank fingerprints, so the next Run works the scores
  out again, as for any other change.

## User Stories

1. As the Candidate, I want to upload my CV from the board, so that I can finish setup without editing files.
2. As the Candidate, I want the upload control easy to find before and after setup, so that I never have to look for
   it.
3. As the Candidate, I want a file that can't be used refused with the reason in plain words, so that I know what to
   fix (wrong type, too big, unreadable, no text, no AI option).
4. As the Candidate, I want to see that my CV is being read, so that a slow read doesn't look broken.
5. As the Candidate, I want to review what was read before it is used, so that nothing about me is wrong.
6. As the Candidate, I want anything not in my CV left out and listed, so that the agent never claims what I didn't
   write.
7. As the Candidate, I want my titles kept exactly as in my CV, so that nothing is inflated.
8. As the Candidate, I want to see which Application answers my CV would change, from what to what, so that I'm not
   surprised.
9. As the Candidate, I want sensitive answers never taken from my CV, so that only I decide them.
10. As the Candidate, I want "Use this" to make my CV, Fact bank and answers current together, so that they never
    disagree.
11. As the Candidate, I want "Discard" to leave everything as it was, so that a bad read costs nothing.
12. As the Candidate, I want an answer I edit after an import to stay, so that my newest information wins.
13. As the Candidate, I want to be asked before a new upload replaces my CV and the data drawn from it, so that I
    don't overwrite it by accident.
14. As the Candidate, I want the readability check shown once my CV is in use, so that I know how applicant tracking
    systems will read it.
15. As the Candidate, I want my Jobs scored again after an import, so that the board reflects my new CV.
16. As the Candidate, I want my CV and its draft to stay on my computer only, so that my data is never shared or
    committed.

## Implementation Decisions

- **Upload request:** `POST /api/cv` with the file as base64 in the board's usual JSON body (`{name, data, replace}`),
  under its own size limit, separate from `MAX_BODY`: the board reads up to 16 MB, so a CV over the general file limit
  (2.5 MB) is refused saying its size rather than as an unreadable request (decided in ticket 01). Loopback only, like
  every board request. Refusals are 400 with the reason; a 409 with `confirm` says a CV or Fact bank exists and
  `replace` wasn't given, so the page asks first (the server enforces the confirmation, not only the page).
- **Staging:** an accepted upload is kept as the pending import under `profile/import/` (git-ignored, ADR-0001): the
  file, then the draft and its fact-check report. One pending import at a time; a new upload replaces it.
- **Reading:** a background task like Run now, calling the configured AI (`llm.complete_json`). The prompt treats the
  CV's text as data, never instructions (the `<cv>` tag is in the AI's untrusted-data note). Its state (reading,
  ready, failed with the reason) comes from `GET /api/cv`; the page asks again every 1.5 s while it reads, since live
  refresh follows the tracker, not files in `profile/` (decided in ticket 01).
- **Fact check (rules, no AI):** run on the draft before it is shown. A role title, company, institution, degree,
  certification and bullet must appear in the CV's text (folded, whitespace-normalized); every number in the draft
  must appear in it (as `cv/guard.py` checks generated material); contact email, phone and LinkedIn must appear in
  it. What fails is removed and recorded as left out. `verified_equivalents` is always empty in a draft.
- **Application answers from the CV:** only these non-sensitive ones: `identity.city`, `identity.state`,
  `identity.country`, `identity.current_company` and `identity.current_title` (the role whose end is "present", title
  exactly as written), `identity.english_level` / `portuguese_level` / `spanish_level` (from languages),
  `identity.linkedin_url`. Each must pass the fact check and the Application answers' own validation, or is listed
  as left out. An answer the CV doesn't state is left as it is. An empty LinkedIn answer stays empty, as forms
  already take the CV's address; one the Candidate typed follows the new CV (decided in ticket 03).
- **Dates belong to their entry:** a role's dates must be written next to its title (a school's next to its name, a
  certification's next to its name), not merely somewhere in the CV, so a past role can't pass as the current one.
- **Use this:** one operation that moves the CV into `profile/` as the master CV (removing the previous file), points
  `paths.master_cv` at it in `config/settings.local.yaml` when the name differs from the default, writes the Fact bank
  and saves the answers through `answers.save`. Then the pending import is removed.
- **Board placement:** the Finish setup Fact bank item gets the upload control and its wording changes from "make it
  by hand" to "upload your CV". After setup, "Your CV" stays reachable from the board (where exactly is decided in
  the design check of ticket 05, with `/impeccable shape`).

## Testing Decisions

- Tests drive the board from outside, as the page does, and use the fictional example candidate's CV
  (`profile.example/master_cv.pdf`) only. The AI is faked, as the other AI tests do.
- **Seam 1, the board's JSON interface:** upload accepted and refused (each reason), the replace confirmation (409
  without `replace`), reading state, the draft and its left-out list, Use this and Discard.
- **Seam 2, the import without the board:** the fact check (a made-up title, number or bullet is left out), the
  answers it would change, and Use this leaving the master CV, settings, Fact bank and answers as expected; freshness
  then sees the change.
- **Seam 3, browser:** choose a file, see it read and reviewed, Use this; a refused file; the replace confirmation.
  Marked as browser tests.
- **Design check:** every new view in light and dark, 1366 and 390 wide, with fictional data only.

## Out of Scope

- A form on the board for editing the Fact bank itself (contact details, roles, bullets): its own ticket later.
- Keeping more than the latest CV.
- Reading a CV without an AI option.
- Proving `verified_equivalents` from the CV: it stays the Candidate's work with Claude Code.
- Stories (`profile/stories.yaml`) and the cover letter template.

## Further Notes

- Read DESIGN.md and `.impeccable/` before any page change; dark mode is first-class.
- Implementers never read or copy `profile/`, `CLAUDE.local.md`, `.env`, `data/` or `config/settings.local.yaml`.
- Update GLOSSARY (Fact bank: "drawn from their CV, by an import the candidate reviews"; Finish setup checklist) and
  the README's setup section.
