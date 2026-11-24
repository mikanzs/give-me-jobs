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

**Status:** claimed

- [ ] `main` exists with a first commit containing code, shared defaults, the example candidate, docs and `.scratch`, and none of the personal locations
- [ ] Author identity is set in the repository's own config only; global config is untouched
- [ ] The guard is versioned in the repo and activated through repo-local configuration
- [ ] The guard rejects a staged file containing the local Candidate's email, a personal path, or a key-shaped string, and accepts the same change without it (tested in a temporary repo)
- [ ] A hygiene test asserts that tracked files include none of the personal paths and that the ignore rules cover them
