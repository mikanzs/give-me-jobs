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

**Status:** ready-for-agent

- [ ] Seam 1: 409 without `replace` when a CV or Fact bank exists; accepted with it; no confirmation on a first upload
- [ ] Browser test: the confirmation, Keep current uploads nothing, Replace uploads
