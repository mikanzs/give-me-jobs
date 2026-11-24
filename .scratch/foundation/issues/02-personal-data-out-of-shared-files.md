# 02: Personal data out of shared files

**What to build:** Personal data and personal choices move to the git-ignored locations named in ADR-0001, and the
Candidate's existing install keeps working unchanged:
- Preferences gain a local override layered over the shared defaults.
- Personal agent rules move to a personal instructions file.
- A new Candidate with no profile gets "onboarding needed" instead of example data.

See spec: Foundation (Personal data separation).

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Ignore rules cover the personal profile folder, the personal instructions file, the local Preferences override, the environment file and the data folder
- [x] The settings loader deep-merges the local Preferences override over the shared defaults; the agent never writes the shared defaults
- [x] Shared agent instructions contain only generic rules plus "never commit personal information or secrets"; the Candidate's personal rules live in the personal instructions file
- [x] With no personal Fact bank present, prepare and apply refuse with an "onboarding needed" message, and `gmj doctor` reports it; the example is never used as a real Fact bank
- [x] The Candidate's current personal profile keeps working with no manual steps (`doctor`, an offline Run)
- [x] README explains the example candidate and the personal-data rule

## Comments

- 2026-11-24: Done in the main checkout before git existed; lands in the first commit (foundation 03). `.gitignore` anchors `/profile/`, `/CLAUDE.local.md`, `/config/settings.local.yaml`, `/data/` and `.env` (`profile.example/` stays tracked); `load_settings` deep-merges `config/settings.local.yaml` over `config/settings.yaml`; personal CLAUDE.md lines moved to `CLAUDE.local.md`; with no personal Fact bank (or one pointing into `profile.example/`) `prepare`/`apply` return `onboarding_needed`, `gmj doctor` shows it, and `cover-letter`, `cv check`, `interview` stop. Leftover personal details removed from `cv/ats.py` (degree now from the Fact bank), `interview/__init__.py`, the eligibility city list (also dropped a small city) and README; `years_pm` no longer defaults to a hard-coded start date. Suite 73 passed + 1 known network-dependent failure. Real install checked on a throwaway copy: `doctor` and an offline Run work unchanged. Follow-up: without a Fact bank, `evaluate` still scores jobs against an empty profile and moves them out of `new`.
- 2026-11-24: Landed in the first commit, `a17bac1` (foundation 03).
