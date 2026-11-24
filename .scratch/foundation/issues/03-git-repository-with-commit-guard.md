# 03: Git repository with commit guard

**What to build:** The project becomes a git repository on `main`. Commits are authored with the Candidate's GitHub
handle and GitHub no-reply address, set in the repository's own config only.

A versioned pre-commit guard blocks any commit that stages:
- a personal path;
- the Candidate's own name, email or phone, read at commit time from the local Fact bank so the guard itself holds
  no personal data;
- API-key-shaped strings.

The first commit contains no personal data. See spec: Foundation (Version control) and ADR-0001.

**Blocked by:** 01 (Fictional example candidate), 02 (Personal data out of shared files)

**Status:** resolved

- [x] `main` exists with a first commit containing code, shared defaults, the example candidate, docs and `.scratch`, and none of the personal locations
- [x] Author identity is set in the repository's own config only; global config is untouched
- [x] The guard is versioned in the repo and activated through repo-local configuration
- [x] The guard rejects a staged file containing the local Candidate's email, a personal path, or a key-shaped string, and accepts the same change without it (tested in a temporary repo)
- [x] A hygiene test asserts that tracked files include none of the personal paths and that the ignore rules cover them

## Comments

- 2026-11-24: Landed in the first commit, `a17bac1` ("foundation: initial commit (personal data excluded per ADR-0001)"): 109 files and none of the personal locations. The commit went through the guard. Repo-local `user.name`/`user.email` are the GitHub handle and no-reply address, plus `core.hooksPath=.githooks`. There is no global git config on this machine, and none was created.
  - The guard is `.githooks/pre-commit`, a POSIX sh launcher committed as mode 100755, plus `.githooks/commit_guard.py`. The launcher runs the guard with the checkout's `.venv` Python, then `$VIRTUAL_ENV`, then `python3`/`python`. The guard checks the staged blobs (not the working tree) for personal paths, API-key-shaped strings and private keys. It also checks for the Candidate's name (full, or first + last, any case or spacing, accents optional), email and phone (last 8 digits, any formatting). These values are read at commit time from `profile/master_profile.yaml` `contact`. It reports only the path and the kind of match.
  - With no Fact bank, only the contact check is skipped. An unreadable Fact bank, or missing PyYAML, blocks the commit without echoing the file. A linked worktree (which never has `profile/`) uses the main checkout's Fact bank.
  - Tests: `tests/test_commit_guard.py` covers real commits in throwaway repos with a fictional Fact bank. `tests/test_personal_data.py` now checks that `git add -A` in a temporary repo tracks no personal or Claude Code runtime path, and that this checkout tracks none and ships the hook as executable. `.gitignore` also ignores `/.claude/settings.local.json` and `/.claude/*.lock`. Suite: 110 passed, plus the 1 known network-dependent failure (foundation 05).
  - For later tickets: setup (07) must run `git config core.hooksPath .githooks`. The guard only reads the default Fact bank location, not a `paths.master_profile` override. Tests must build key-shaped strings at runtime, or the guard blocks the test file.
