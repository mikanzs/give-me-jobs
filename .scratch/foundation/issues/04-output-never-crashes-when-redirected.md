# 04: Output never crashes when redirected

**What to build:** On Windows, every `gmj` command works when its output goes to a file, a pipe or a scheduled task,
and accents and symbols stay readable. Today it crashes on the first arrow or dash. See spec: Foundation (Output
encoding).

**Blocked by:** 03 (Git repository with commit guard)

**Status:** resolved

- [x] The CLI reconfigures stdout and stderr to UTF-8, replacing unencodable characters, before printing anything
- [x] `gmj doctor`, run as a real program with output redirected to a file under a legacy Windows code page, exits 0 and the file holds correct UTF-8
- [x] Scheduled-task wrappers also enable the interpreter's UTF-8 mode

## Comments

- 2026-11-24: Merged into `spec/foundation` in `0e7774d` from ticket commit `e838197`. `gmj`'s `main()` now reconfigures stdout and stderr to UTF-8 with `errors="replace"` before Typer runs, and the Windows scheduled-task `.cmd` wrappers set `PYTHONUTF8=1`.
  - Tests: 3 added in `tests/test_redirected_output.py` (Seam 3, a real `gmj` process under a forced `cp1252` code page in a workspace whose path holds accents and symbols). They cover `gmj doctor` redirected to a file, a usage error redirected to stderr, and `gmj schedule show` wrappers on Windows. Suite: 113 passed, plus the 1 known network-dependent failure (foundation 05).
  - Also fixed: `gmj schedule show` crashed on Windows because the wrappers dict was keyed by `Path` objects, which JSON can't serialize as keys. The keys are now converted to strings before printing.
