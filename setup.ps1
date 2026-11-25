# Windows setup (PowerShell):  powershell -ExecutionPolicy Bypass -File setup.ps1
# Same steps as setup.sh, plus the desktop shortcut to the Job board. Safe to re-run at any time: it never overwrites
# personal files or local Preferences.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Invoke-Step([string]$What, [scriptblock]$Command) {
    Write-Host "`n== $What"
    $ErrorActionPreference = "Continue"  # native tools report progress on stderr; their exit code decides
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "setup stopped: $What failed (exit code $LASTEXITCODE)" }
}

# uv provides a supported Python, whatever is installed system-wide, plus the dependencies pinned in uv.lock
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Invoke-Step "uv not found: installing it with its official standalone installer (https://docs.astral.sh/uv/)" {
        powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    }
    # The installer adds uv to the user PATH for new terminals; make it visible to this one too
    foreach ($dir in @("$env:USERPROFILE\.local\bin", $env:XDG_BIN_HOME, $env:UV_INSTALL_DIR)) {
        if ($dir) { $env:Path = "$dir;$env:Path" }
    }
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "setup stopped: uv was installed but is not on PATH yet. Open a new terminal and run setup again."
    }
}

# Without the contributors' extras; --inexact keeps them when a contributor added them (uv sync --extra dev)
Invoke-Step "Python and dependencies from uv.lock" { uv sync --locked --inexact }
Invoke-Step "Chromium for browser automation" { uv run --no-sync playwright install chromium }
Invoke-Step "Local files from templates (existing ones are never overwritten)" {
    uv run --no-sync python -m give_me_jobs.local_files .
}
Invoke-Step "Git: commit guard and commit identity" {
    $inCheckout = $false
    if (Get-Command git -ErrorAction SilentlyContinue) {
        git rev-parse --is-inside-work-tree 2>$null | Out-Null
        $inCheckout = $LASTEXITCODE -eq 0
    }
    if (-not $inCheckout) {
        Write-Host "  not a git checkout (or git is not installed): commit guard not activated"
        $global:LASTEXITCODE = 0
        return
    }
    git config --local core.hooksPath .githooks
    if ($LASTEXITCODE -ne 0) { return }
    Write-Host "  commit guard active (git core.hooksPath = .githooks)"
    # The identity is personal, so setup never sets one: it only checks this repository has its own
    $name = "$(git config --local user.name 2>$null)".Trim()
    $email = "$(git config --local user.email 2>$null)".Trim()
    if ($name -and $email) {
        Write-Host "  commit identity for this repository: $name <$email>"
    } else {
        Write-Host "  no commit identity for this repository yet: commits here would carry your global git name and email."
        Write-Host "  To keep your real email out of the history, set a GitHub no-reply identity for this repository only:"
        Write-Host '    git config --local user.name "<your GitHub username>"'
        Write-Host '    git config --local user.email "<id>+<your GitHub username>@users.noreply.github.com"'
        Write-Host "  (your no-reply address is listed at https://github.com/settings/emails)"
    }
    $global:LASTEXITCODE = 0  # a missing identity is advice, not a failure
}
$schedule = "Schedule: weekday Runs and the weekly review (Preferences: schedule.*, apply.mode)"
if ($env:GMJ_SKIP_SCHEDULE -eq "1") {
    Write-Host "`n== $schedule"
    Write-Host "  skipped (GMJ_SKIP_SCHEDULE=1): scheduled tasks left as they are"
} else {
    # Re-running replaces the two tasks; they run this folder, so install from the checkout you keep
    Invoke-Step $schedule { uv run --no-sync gmj schedule install }
}
$shortcut = "Desktop shortcut: give-me-jobs opens the Job board"
if ($env:GMJ_SKIP_SHORTCUT -eq "1") {
    Write-Host "`n== $shortcut"
    Write-Host "  skipped (GMJ_SKIP_SHORTCUT=1): desktop shortcut left as it is"
} else {
    # Re-running replaces the shortcut; it opens this folder's board, so create it from the checkout you keep
    Invoke-Step $shortcut { uv run --no-sync python -m give_me_jobs.board.shortcut . }
}
Invoke-Step "gmj init: the tracker, the baseline ATS check of your CV (once you have a Fact bank), then gmj doctor" {
    uv run --no-sync gmj init
}

Write-Host "`nDone. Run commands with: uv run gmj <command>   (or activate first: .\.venv\Scripts\Activate.ps1)"
