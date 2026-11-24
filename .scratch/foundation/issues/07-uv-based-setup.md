# 07: uv-based setup

**What to build:** One setup command on Windows, with the same steps on macOS and Linux, uses uv to install:
- a supported Python, whatever is installed system-wide;
- dependencies from a committed lockfile;
- the Chromium runtime;
- local files created from templates, without overwriting personal ones.

It also activates the commit guard and ends with `gmj doctor`. Re-running it is always safe. See spec: Foundation
(Setup).

**Blocked by:** 02 (Personal data out of shared files), 03 (Git repository with commit guard)

**Status:** resolved

- [x] Setup installs uv via its official standalone installer when missing, then syncs from the committed lockfile
- [x] Setup works on a machine whose default `py -3` is older than the project's minimum Python
- [x] Re-running setup never overwrites personal files or local Preferences
- [x] Setup activates the commit guard and ends with `gmj doctor`
- [x] README's quick start describes the uv-based setup

## Comments

- Merged into `spec/foundation` as 0ca8422 (ticket commit cc03b89). No textual conflicts: foundation 05 changed none
  of the ticket's files. One semantic overlap, resolved in the merge: the `clone` fixture in `tests/test_setup.py`
  copied all of `config/`, so a machine's `config/settings.local.yaml` would have leaked into the "fresh clone". It
  now skips that file, like foundation 05's `workspace` fixture. Main checkout venv synced with `uv sync --extra dev`.
  Suite after merge: 131 passed, 0 failed.
- `setup.ps1` was run twice in a worktree: exit 0 both times, and the second run was a no-op (nothing created or
  changed).
- uv picked Python 3.11 for `.venv/` although `py -3` resolves to 3.8 on this machine.
- Setup sets only the commit guard's hook path (`git config --local core.hooksPath .githooks`), not the git identity:
  the identity is personal and already set repo-locally.
- `setup.sh` is now committed as executable (100755).
- The uv-install branch (uv missing, official standalone installer) was reviewed but not run, since uv is already on
  this machine.
- 2026-11-24 (code review): setup step 4 ("Configure git: identity and hook path") is read as "set the hook path; check for a repo-local identity and, if missing, print how to set a GitHub no-reply one" — setup never hard-codes an identity because it is personal. Implemented in ticket/foundation-review.
