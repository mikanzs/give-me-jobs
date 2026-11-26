# 10: Preferences page

**What to build:** A Preferences page edits:
- search: queries, sources, freshness, thresholds, companies to watch;
- applying: Apply mode, with confirmation before auto, daily maximum, browser visibility;
- schedule: days and times, re-installing the scheduled tasks on change;
- the AI option;
- the Fit weights and preferred industries;
- board view (hidden columns, sort order), remembered in the browser.

Values are validated. Everything is saved only to the local Preferences override, never to the shared defaults.
Secrets show only "set" or "missing". See spec: Job board (Preferences).

**Blocked by:** 03 (Read-only Kanban), foundation 02 (Personal data out of shared files), foundation 08 (Claude Code
as the default AI), foundation 09 (Weekday schedule in dry run), transparent-scores 02 (Fit weights and industries
as Preferences)

**Status:** resolved

- [x] Saving writes only the local override; the shared defaults file is byte-for-byte unchanged
- [x] Invalid values are refused with a plain reason
- [x] Switching to auto requires an explicit confirmation
- [x] Schedule changes re-install the scheduled tasks
- [x] No secret value appears in any response
- [x] The board works when browser storage is unavailable

## Comments

- Implemented in ticket commit adad7f6; merged into `spec/job-board` in merge commit 6ec119b.
