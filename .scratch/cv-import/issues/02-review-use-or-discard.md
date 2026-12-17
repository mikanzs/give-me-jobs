# 02: Review the draft, then Use this or Discard

**What to build:**
- **Review:** the ready draft is shown for review: contact, roles with dates and bullets (titles exactly as written),
  education, certifications, languages, skills, product experience start, and what was left out and why.
- **Use this** (`POST /api/cv/use`): in one operation, the uploaded CV becomes the master CV in `profile/` (the
  previous file removed: only the latest CV is kept), `paths.master_cv` follows in `config/settings.local.yaml` when
  the name differs from the default, and the draft becomes the Fact bank. The pending import is removed. The
  readability check is shown next, and the Finish setup Fact bank item is done.
- **Discard** (`POST /api/cv/discard`): the pending import is removed; nothing else changes.
- **Freshness:** after Use this, the next Run sees the master CV and Fact bank changed and works the scores out again.

See spec: CV import (Solution: review, Use this, Discard; Implementation Decisions: Use this).

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Seam 1: Use this and Discard; each refused when no draft is ready
- [ ] Seam 2: after Use this, master CV, settings and Fact bank are as expected and freshness reports the change
- [ ] Browser test: review the example CV's draft, Use this, see the readability check; Discard on another upload
