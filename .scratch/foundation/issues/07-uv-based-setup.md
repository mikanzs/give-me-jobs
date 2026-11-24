# 07: uv-based setup

**What to build:** One setup command on Windows, with the same steps on macOS and Linux, uses uv to install:
- a supported Python, whatever is installed system-wide;
- dependencies from a committed lockfile;
- the Chromium runtime;
- local files created from templates, without overwriting personal ones.

It also activates the commit guard and ends with `gmj doctor`. Re-running it is always safe. See spec: Foundation
(Setup).

**Blocked by:** 02 (Personal data out of shared files), 03 (Git repository with commit guard)

**Status:** ready-for-agent

- [ ] Setup installs uv via its official standalone installer when missing, then syncs from the committed lockfile
- [ ] Setup works on a machine whose default `py -3` is older than the project's minimum Python
- [ ] Re-running setup never overwrites personal files or local Preferences
- [ ] Setup activates the commit guard and ends with `gmj doctor`
- [ ] README's quick start describes the uv-based setup
