# 01: Fictional example candidate, tests run on it

**What to build:** The repository gains a complete fictional example candidate: a different, made-up person with a
Fact bank, Application answers (every sensitive field unknown), stories, a cover-letter template and a single-column
text CV in PDF. The test workspace is built from this example instead of the real profile. Every existing test is
migrated to fictional data with the same assertions, so the suite passes on a machine with no personal profile at all.
See spec: Foundation.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] A fictional example profile exists alongside (not inside) the personal profile folder. It is rich enough that every existing guard test has an equivalent: fabricated numbers, tools not in the bank, verified equivalents, bullet ids
- [x] The example CV is a real, parseable single-column PDF of the fictional candidate
- [x] The test workspace fixture copies the example profile, never the personal one
- [x] No test, fixture or test comment contains the real Candidate's name, contact details, employers or achievements
- [x] A test proves the workspace never reads the personal profile folder
- [x] The full suite passes, with the same count as before plus the new tests, while the personal profile folder is temporarily absent

## Comments

- 2026-11-24: Done in the main checkout before git existed; lands in the first commit (foundation 03). Suite 68 passed + 1 known network-dependent failure (fixed by foundation 05). Example candidate is fictional ("Marina Costa Ventura"); tests guard against reading the personal profile folder.
- 2026-11-24: Landed in the first commit, `a17bac1` (foundation 03).
