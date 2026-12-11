# 05: Preferences polish

**What to build:**
- Every Preferences field uses the same control style (height, border, radius, focus ring, dark scheme): today the
  Companies to watch inputs and selects are smaller and unstyled next to the other fields.
- The Companies to watch table stacks into one block per company at narrow widths (labels shown per field), with
  "Remove" reachable; no sideways page scroll.
- The section index works on a phone: check it at 390 wide and fix what fails (e.g. a jump select or a scrolling
  chip row, as the audit suggested).
- Each section's Save and its result message are seen near the section saved.

Design check (see spec): Preferences top, Search with Companies to watch, Application answers and the index, light and
dark, 1366 and 390 wide.

See spec: Board design (Preferences).

**Blocked by:** 04

**Status:** ready-for-agent

- [ ] One control style for every field, light and dark
- [ ] Companies to watch usable at 390 wide
- [ ] Section index usable at 390 wide
- [ ] Design check done
