# 03: The import sets the Application answers the CV states (newest wins)

**What to build:**
- **Which answers:** only `identity.city`, `identity.state`, `identity.country`, `identity.current_company`,
  `identity.current_title` (the role whose end is "present", title exactly as written), `identity.english_level`,
  `identity.portuguese_level`, `identity.spanish_level` and `identity.linkedin_url`. Each must pass the fact check
  and the Application answers' own validation. Sensitive answers are never touched.
- **Review:** the draft lists each answer it would change, current → new. An answer the CV doesn't state is left as
  it is and not listed.
- **Use this** saves them with the Fact bank (`answers.save`). An answer the Candidate edits afterwards stays until the
  next import.

See spec: CV import (Solution: The newest information wins; Implementation Decisions: Application answers from the CV).

**Blocked by:** 02

**Status:** resolved

- [x] Seam 2: the answers a draft would change, and only those; none sensitive
- [x] Seam 1: Use this sets them; a later edit in Application answers is kept; a new import sets them again
- [x] Browser test: the changed answers in the review

## Comments

- **Where the Candidate lives** comes from the AI's read as `place` (city, state, country as the CV writes them),
  fact-checked like the rest; the current company and title, the language levels and LinkedIn come from the checked
  draft. Each passes the Application answers' own field checks (`preferences.FIELDS`), or is dropped.
- **LinkedIn:** an empty answer stays empty, since forms already take the CV's address (`preferences.FROM_THE_CV`);
  one the Candidate typed follows the new CV.
- **The review** lists only answers that would change ("Current title: Product Manager → Senior Product Manager"),
  worked out when shown, so an answer edited after the read is compared as it is now.
- **Use this** saves them through `answers.save`; an answers path pointing at the fictional example candidate moves to
  `profile/application_answers.yaml`, as for the Fact bank and CV.
