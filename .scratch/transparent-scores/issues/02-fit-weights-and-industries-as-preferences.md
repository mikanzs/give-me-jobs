# 02: Fit weights and favourite industries become Preferences

**What to build:** The Fit component weights and the preferred industries and signals move from code into
Preferences.
- The shared defaults keep today's weights and an empty preferred-signals list.
- The Candidate's current list moves to their local Preferences override.
- Weights that don't add up to 100 are scaled, and the scaled values are shown.

See spec: Transparent scores (Fit score).

**Blocked by:** 01 (One explanation format), foundation 02 (Personal data out of shared files)

**Status:** resolved

- [x] Changing a weight in Preferences changes the Fit score accordingly
- [x] Preferred signals in Preferences affect the score; with none set, no industry gets a bonus
- [x] Weights not adding up to 100 are scaled, and the explanation reports the scaled values
- [x] The shared defaults contain no personal preferred industries; the Candidate's list lives only in the local override

## Comments

- 2026-11-24: merged in d68cdce from ticket commit a118716 (+ merge 0b6e07f reconciling with ticket 03); 203 tests green.
- Keys: scoring.fit.weights (component key -> number; defaults 25/20/20/15/10/10) and scoring.fit.preferred_signals (list of strings, empty by default; a local list replaces the default). Weights not summing to 100 are scaled to whole points and the explanation says so.
- With neutral shared defaults, sample-job scores drop (e.g. 97->91); the Candidate's previous list was migrated to their git-ignored local Preferences by the orchestrator, so their scores match the old ones.
