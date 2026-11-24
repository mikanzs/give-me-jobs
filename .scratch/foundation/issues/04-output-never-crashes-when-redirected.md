# 04: Output never crashes when redirected

**What to build:** On Windows, every `gmj` command works when its output goes to a file, a pipe or a scheduled task,
and accents and symbols stay readable. Today it crashes on the first arrow or dash. See spec: Foundation (Output
encoding).

**Blocked by:** 03 (Git repository with commit guard)

**Status:** ready-for-agent

- [ ] The CLI reconfigures stdout and stderr to UTF-8, replacing unencodable characters, before printing anything
- [ ] `gmj doctor`, run as a real program with output redirected to a file under a legacy Windows code page, exits 0 and the file holds correct UTF-8
- [ ] Scheduled-task wrappers also enable the interpreter's UTF-8 mode
