# 02: Fit weights and favourite industries become Preferences

**What to build:** The Fit component weights and the preferred industries and signals move from code into
Preferences.
- The shared defaults keep today's weights and an empty preferred-signals list.
- The Candidate's current list moves to their local Preferences override.
- Weights that don't add up to 100 are scaled, and the scaled values are shown.

See spec: Transparent scores (Fit score).

**Blocked by:** 01 (One explanation format), foundation 02 (Personal data out of shared files)

**Status:** ready-for-agent

- [ ] Changing a weight in Preferences changes the Fit score accordingly
- [ ] Preferred signals in Preferences affect the score; with none set, no industry gets a bonus
- [ ] Weights not adding up to 100 are scaled, and the explanation reports the scaled values
- [ ] The shared defaults contain no personal preferred industries; the Candidate's list lives only in the local override
