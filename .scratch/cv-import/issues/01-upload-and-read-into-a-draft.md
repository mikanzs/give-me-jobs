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

**Status:** resolved

- [x] Seam 1: upload accepted; each refusal with its reason; reading → ready state in the board's data
- [x] Seam 2: the fact check leaves out a made-up title, number and bullet, and keeps what the CV holds
- [x] Nothing is written outside `profile/import/`; nothing personal is logged
- [x] Browser test: upload the example CV, see it read; upload a refused file

## Comments

- **Where:** a "Your CV" page in the top bar (Board · Latest search · Your CV · Preferences), so it is always one
  click away; the Finish setup Fact bank item now says "Upload your CV" and its button opens that page. (Ticket 05's
  placement, brought forward: the upload had to be reachable to be usable.)
- **The board's data:** `GET /api/cv` gives the pending import's state; the page asks again every 1.5 s while it
  reads, instead of live refresh (which follows the tracker, not files in `profile/`).
- **The read** runs on a thread in the board (`board/cv.py`); a read the board was closed during shows as failed with
  "Upload it again". A newer upload drops an older read's result.
- **The fact check** (`cv/importer.py`) compares folded, whitespace-normalised text; phones by their digits, LinkedIn
  without `https://www.`, dates as "February 2023", "02/2023" or "2023-02" (English, Portuguese, Spanish month names).
  A role whose title or dates fail is left out whole; ids are given anew.
- **Upload size:** `/api/cv` reads up to 16 MB so an oversized CV is refused saying its size (2.5 MB limit).
- **Playwright's Chromium** wasn't installed on this machine, so every browser test had been skipped; installed with
  `uv run playwright install chromium`.
