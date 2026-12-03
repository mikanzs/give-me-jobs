# 03: Posting date on cards

**What to build:**
- Compact cards show when the posting was published on its platform: "Posted 12 Nov 2026 · 14 days ago", or
  "Posting date not given".
- Latest search keeps its wording. Both come from one shared place.
- No source invents a posting date:
  - a Job added with `gmj add` has none;
  - Greenhouse no longer falls back to `updated_at`.
- An unknown date is never age-filtered, as today.

Design check (see spec) of the compact card with a date and without one.

See spec: Card at a glance (Posting date; Design check).

**Blocked by:** 01 (Compact cards that expand in place)

**Status:** resolved

- [x] Cards show the date and how long ago, or "Posting date not given"
- [x] Card and Latest search wording come from one place
- [x] Manual adds and Greenhouse postings with only an update date have no posting date, and aren't age-filtered
- [x] Design check done

## Comments

- Implemented in ticket commit 975e535; merged into `spec/card-glance` in merge commit 44c66f7. Suite 739 passed.
  Design check reviewed by the orchestrator. Latest search now shows the same full wording as cards.
