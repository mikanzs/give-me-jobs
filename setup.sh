#!/usr/bin/env bash
# macOS / Linux setup:  ./setup.sh
# Same steps as setup.ps1. Safe to re-run at any time: it never overwrites personal files or local Preferences.
set -euo pipefail
cd "$(dirname "$0")"

step() { printf '\n== %s\n' "$1"; }

# uv provides a supported Python, whatever is installed system-wide, plus the dependencies pinned in uv.lock
if ! command -v uv >/dev/null 2>&1; then
  step "uv not found: installing it with its official standalone installer (https://docs.astral.sh/uv/)"
  if command -v curl >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
  else
    wget -qO- https://astral.sh/uv/install.sh | sh
  fi
  # The installer adds uv to the PATH of new shells; make it visible to this one too
  export PATH="${UV_INSTALL_DIR:-${XDG_BIN_HOME:-$HOME/.local/bin}}:$PATH"
  if ! command -v uv >/dev/null 2>&1; then
    echo "setup stopped: uv was installed but is not on PATH yet. Open a new terminal and run setup again." >&2
    exit 1
  fi
fi

step "Python and dependencies from uv.lock"
uv sync --locked --extra dev

step "Chromium for browser automation"
uv run --no-sync playwright install chromium

step "Local files from templates (existing ones are never overwritten)"
uv run --no-sync python -m give_me_jobs.local_files .

step "Commit guard"
if command -v git >/dev/null 2>&1 && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  git config --local core.hooksPath .githooks
  echo "  active (git core.hooksPath = .githooks)"
else
  echo "  not a git checkout (or git is not installed): commit guard not activated"
fi

step "Schedule: weekday Runs and the weekly review (Preferences: schedule.*, apply.mode)"
if [ "${GMJ_SKIP_SCHEDULE:-}" = "1" ]; then
  echo "  skipped (GMJ_SKIP_SCHEDULE=1): cron entries left as they are"
else
  # Re-running replaces the two cron lines; they run this folder, so install from the checkout you keep
  uv run --no-sync gmj schedule install
fi

step "gmj doctor"
uv run --no-sync gmj doctor

printf '\nDone. Run commands with: uv run gmj <command>   (or activate first: source .venv/bin/activate)\n'
