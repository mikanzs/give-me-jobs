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

**Status:** ready-for-agent

- [ ] Seam 2: the answers a draft would change, and only those; none sensitive
- [ ] Seam 1: Use this sets them; a later edit in Application answers is kept; a new import sets them again
- [ ] Browser test: the changed answers in the review
