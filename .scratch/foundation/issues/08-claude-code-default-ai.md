# 08: Claude Code as the default AI

**What to build:** A `claude_code` AI option runs Claude Code non-interactively, using the Candidate's subscription,
for every AI feature: scoring, tailoring, cover letters, answers, email classification and mock interviews. It
becomes the default.
- All Claude Code tools are disabled and it runs from a neutral directory, so a job posting can never make it act.
- `gmj doctor` confirms sign-in.
- Hitting the usage limit falls back to rules-based scoring for the rest of the Run, with a note.
- Other AI options remain selectable and unchanged.

See spec: Foundation (Claude Code AI option).

**Blocked by:** 03 (Git repository with commit guard)

**Status:** resolved

- [x] With the option selected, AI calls go through Claude Code with:
  - the prompt on stdin;
  - the system prompt, including the untrusted-data note, passed as Claude Code's system prompt;
  - JSON output;
  - every tool disabled;
  - no session persistence;
  - a neutral working directory;
  - a timeout.
- [x] Main and fast models come from Preferences as Claude Code model aliases
- [x] Multi-turn chat works by sending the transcript as one prompt
- [x] `gmj doctor` reports whether Claude Code is found and signed in
- [x] A usage-limit or auth failure leads to rules-based scoring for the rest of the Run, recorded in the report
- [x] Tested via a fake `claude` executable on PATH that records its arguments and stdin

## Comments
- Merged into `spec/foundation` as 0053da6 (ticket commit c898d81). Full suite: 140 passed.
- Claude Code runs as `claude -p --output-format json --model <alias> --system-prompt-file <tmp> --tools ""
  --strict-mcp-config --disable-slash-commands --no-session-persistence`. The prompt goes on stdin, the working
  directory is an empty temporary folder, the timeout is 300s with a process-tree kill, and ANTHROPIC_API_KEY is
  removed from the child's environment.
- The one real `gmj doctor` call reported "found and signed in".
- A usage-limit or auth failure makes `available` False for the rest of the process, and the daily report says why.
- Merge: README quick start conflicted (07's `uv run` prefixes, 08's sign-in line); both kept. `tests/conftest.py`,
  `cli.py` `doctor` and `.env.example` merged cleanly, and 04's doctor test still sets `provider: none`.
