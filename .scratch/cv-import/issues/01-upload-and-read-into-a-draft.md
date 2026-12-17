# 01: Upload a CV and read it into a checked draft

**What to build:**
- **Upload:** `POST /api/cv` (`{name, data}`, base64) accepts a `.pdf` / `.docx` within the general file limits that
  parses and holds text, and keeps it as the pending import under `profile/import/`. Refusals (wrong type, too big,
  unreadable, no text, no working AI option) are 400 with the reason in the Candidate's words, and change nothing.
- **Reading:** an accepted upload starts a background read: the AI turns the CV's text into a draft Fact bank (same
  shape as `master_profile.yaml`). The CV's text is data, never instructions.
- **Fact check:** before the draft is kept, anything the CV's text doesn't hold (titles, companies, bullets, numbers,
  education, certifications, contact details) is removed and listed as left out. `verified_equivalents` is empty.
- **State on the board:** the board's data says whether an import is reading, ready (with the draft and the left-out
  list) or failed (with the reason).
- **Page:** the Finish setup Fact bank item offers "Upload your CV" (file picker, .pdf/.docx), shows a refusal's
  reason, shows that the CV is being read, then shows the draft read-only (review buttons come in 02).

See spec: CV import (Solution; Implementation Decisions: Upload request, Staging, Reading, Fact check).

**Status:** ready-for-agent

- [ ] Seam 1: upload accepted; each refusal with its reason; reading → ready state in the board's data
- [ ] Seam 2: the fact check leaves out a made-up title, number and bullet, and keeps what the CV holds
- [ ] Nothing is written outside `profile/import/`; nothing personal is logged
- [ ] Browser test: upload the example CV, see it read; upload a refused file
