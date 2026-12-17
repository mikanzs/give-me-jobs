# 04: Uploading again asks before overwriting

**What to build:**
- **Server:** `POST /api/cv` refuses with 409 and `confirm` when a master CV or Fact bank already exists and the
  request doesn't carry `replace: true`.
- **Page:** when the Candidate already has a CV or Fact bank, choosing a file asks first, in the board's existing
  question dialog: "Replace your CV? Once you use the new one, your current CV, your Fact bank and the Application
  answers your CV states will be overwritten." with [Replace] and [Keep current]. Esc and [Keep current] upload
  nothing.

See spec: CV import (Solution: Uploading again asks first).

**Blocked by:** 03

**Status:** resolved

- [x] Seam 1: 409 without `replace` when a CV or Fact bank exists; accepted with it; no confirmation on a first upload
- [x] Browser test: the confirmation, Keep current uploads nothing, Replace uploads

## Comments

- **Order:** a file that can't be used is refused for its own reason first; only a usable one gets the question, so
  the Candidate is never asked to replace their CV with a file that would then be refused.
- **The server decides:** `importer.accept` raises AskFirst (409, with `confirm`) unless `replace` is true, whenever the
  Candidate has a CV or a Fact bank of their own; the page asks on that answer and sends the same file again.
- **The dialog** follows Not interested: the overwriting choice (Replace) is filled ink, Keep current is focused first,
  and Esc keeps the current CV.
