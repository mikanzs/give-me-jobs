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

**Status:** resolved

- [x] Seam 1: Use this and Discard; each refused when no draft is ready
- [x] Seam 2: after Use this, master CV, settings and Fact bank are as expected and freshness reports the change
- [x] Browser test: review the example CV's draft, Use this, see the readability check; Discard on another upload

## Comments

- **Use this** writes the Fact bank with notes saying it was read from the CV and looked over on the board, moves the
  upload to `master_cv.<ext>` beside the previous one, removes the previous file when the format changed, and points
  `paths.master_cv` at it in the local Preferences (`preferences.write_local`, renamed from `_write` to be shared).
  A path that points at the fictional example candidate is never written: the Fact bank and CV go to `profile/`
  instead, and the Preferences follow.
- **Your CV in use:** `GET /api/cv` now also gives the CV in use (`current`: file, the day it last changed, and the
  readability check `gmj cv check` reads); the page shows it above the upload.
- **Windows:** the state file is replaced with a short retry, since a file the page is reading can't be replaced on
  Windows (a race the tests caught).
