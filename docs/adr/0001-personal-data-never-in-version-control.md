# Personal data and secrets never enter version control

The repository may become public and be used by other candidates, so nothing personal or secret is ever committed: not the
candidate's CV, Fact bank, Application answers, stories, cover-letter template or personal agent rules, not their
Preferences, and not API keys or email passwords. These live only on the candidate's machine in git-ignored locations
(`profile/`, `CLAUDE.local.md`, `config/settings.local.yaml`, `.env`, `data/`); the repository ships a fictional
`profile.example/` and generic defaults instead, and tests run against the example, never a real profile. We rejected
"commit everything to a private repo for now" because once personal data is in git history, going public means rewriting
that history, which is easy to get wrong and impossible to take back from anyone who already cloned it.
