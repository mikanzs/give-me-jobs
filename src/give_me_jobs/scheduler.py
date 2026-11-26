"""Recurring runs on any PC: cron (Linux/macOS), Task Scheduler (Windows), or a portable built-in daemon (Docker)."""
from __future__ import annotations

import json
import platform
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, time as dtime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .processes import NO_WINDOW

MARK = "# give-me-jobs"
DAYS = {"MON": 0, "TUE": 1, "WED": 2, "THU": 3, "FRI": 4, "SAT": 5, "SUN": 6}
DAY_NAMES = {"MON": "Monday", "TUE": "Tuesday", "WED": "Wednesday", "THU": "Thursday", "FRI": "Friday",
             "SAT": "Saturday", "SUN": "Sunday"}
WEEKDAYS = "MON,TUE,WED,THU,FRI"
INSTALL_HINT = "run setup again (or: uv run gmj schedule install)"


@dataclass(frozen=True)
class Task:
    """One recurring task: what the Candidate calls it and the `gmj` command it runs. Every name, wrapper and log
    file of the schedule comes from here."""

    kind: str  # daily | weekly
    label: str
    gmj: str  # the command, with its options

    @property
    def name(self) -> str:
        """The task's name in Task Scheduler."""
        return f"give-me-jobs-{self.kind}"

    @property
    def command(self) -> str:
        return self.gmj.split()[0]

    def wrapper(self, settings) -> Path:
        """Windows: the .cmd file the task starts."""
        return settings.data_dir / f"{self.command}.cmd"

    def log(self, settings) -> Path:
        return settings.data_dir / "logs" / f"{self.command}.log"


# A weekday Run says it was scheduled, so it never waits for someone at the screen (see `scheduled_apply_mode`)
TASKS = (Task("daily", "weekday Run", "run-daily --scheduled"), Task("weekly", "weekly review", "run-weekly"))


def scheduled_apply_mode(mode: str) -> tuple[str, str | None]:
    """The apply mode a scheduled Run uses for the Candidate's chosen one, and why when they differ. Nobody is at
    the screen, so assisted works as dry run (fill, never submit); auto is kept, since the Candidate chose it."""
    if mode == "assisted":
        return "dry_run", ("apply mode is assisted, which needs you at the screen, so this scheduled Run used dry "
                           "run: forms were filled, nothing was submitted")
    return mode, None


def run_days(settings) -> str:
    """The days of the weekday Run (Preferences `schedule.days`), in week order, as Task Scheduler names them;
    weekdays when none are set."""
    chosen = settings.get("schedule.days") or []
    chosen = {str(d).upper() for d in chosen} if isinstance(chosen, list) else set()
    return ",".join(d for d in DAYS if d in chosen) or WEEKDAYS


def days_words(days: str) -> str:
    """Days as the Candidate reads them: "weekdays", "every day", or the days named ("Monday and Friday")."""
    if days == WEEKDAYS:
        return "weekdays"
    if days == ",".join(DAYS):
        return "every day"
    names = [DAY_NAMES[d] for d in days.split(",")]
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]


def _local_hm(hhmm: str, tz: str) -> tuple[int, int, int]:
    """Convert HH:MM in the configured zone to this machine's local time (returns hour, minute, day shift)."""
    h, m = map(int, hhmm.split(":"))
    now = datetime.now(ZoneInfo(tz))
    target = now.replace(hour=h, minute=m, second=0, microsecond=0)
    local = target.astimezone()
    return local.hour, local.minute, (local.date() - target.date()).days


def console_python() -> str:
    """The Python the scheduled tasks run: the console one, as setup installs them, even from the board started
    without a console (windowless pythonw.exe), so a Run's output goes to its log."""
    exe = Path(sys.executable)
    console = exe.with_name("python.exe")
    return str(console) if exe.name.lower() == "pythonw.exe" and console.exists() else sys.executable


def commands(settings) -> dict:
    root, py = settings.root, console_python()
    tz = settings.get("schedule.timezone", "America/Sao_Paulo")
    daily, weekly = settings.get("schedule.daily_time", "09:00"), settings.get("schedule.weekly_time", "08:30")
    wday, days = settings.get("schedule.weekly_day", "MON"), run_days(settings)
    when = {"daily": (days, *_local_hm(daily, tz)), "weekly": (wday, *_local_hm(weekly, tz))}
    claude = shutil.which("claude")  # a scheduled task starts without the terminal's PATH: keep what works now
    claude_dir = str(Path(claude).parent) if claude else None
    summary = {"daily": f"{daily}", "days": days, "weekly": f"{wday} {weekly}", "timezone": tz}
    if platform.system() == "Windows":
        # small .cmd wrappers avoid schtasks quoting problems with spaces in paths. They are saved as UTF-8:
        # code page 65001 lets cmd read accented paths in them, and UTF-8 mode keeps Python's log readable
        wrappers, install = {}, []
        for task in TASKS:
            lines = ["@echo off", "chcp 65001 >nul", "set PYTHONUTF8=1"]
            if claude_dir:
                lines.append(f'set "PATH={claude_dir};%PATH%"')
            lines += [f'cd /d "{root}"', f'"{py}" -m give_me_jobs.cli {task.gmj} >> "{task.log(settings)}" 2>&1']
            wrappers[task.wrapper(settings)] = "\r\n".join(lines) + "\r\n"
            days, hour, minute, _ = when[task.kind]
            install.append(["schtasks", "/Create", "/F", "/TN", task.name, "/SC", "WEEKLY", "/D", days,
                            "/ST", f"{hour:02d}:{minute:02d}", "/TR", f'"{task.wrapper(settings)}"'])
        return {"method": "windows-task-scheduler", "wrappers": wrappers, "install": install,
                "uninstall": [["schtasks", "/Delete", "/F", "/TN", task.name] for task in TASKS], **summary}
    # the same set-up as the Windows wrappers: Python in UTF-8 mode, and the Claude Code found now on PATH
    env = "PYTHONUTF8=1 " + (f"PATH='{claude_dir}':\"$PATH\" " if claude_dir else "")
    lines = []
    for task in TASKS:
        days, hour, minute, shift = when[task.kind]
        cron_days = ",".join(str((DAYS[d] + 1 + shift) % 7) for d in days.split(","))  # cron: 0=Sun
        lines.append(f"{minute} {hour} * * {cron_days} cd '{root}' && {env}'{py}' -m give_me_jobs.cli {task.gmj} "
                     f">> '{task.log(settings)}' 2>&1 {MARK}")
    return {"method": "cron", "lines": lines, **summary}


def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    """Run a scheduler tool found on PATH. Windows would otherwise prefer System32's copy over the PATH order."""
    exe = shutil.which(cmd[0])
    if not exe:
        raise FileNotFoundError(f"{cmd[0]} not found on PATH")
    return subprocess.run([exe, *cmd[1:]], **NO_WINDOW, **kw)


def install(settings) -> str:
    (settings.data_dir / "logs").mkdir(parents=True, exist_ok=True)
    c = commands(settings)
    if c["method"] == "cron":
        if not shutil.which("crontab"):
            return "crontab not found — use `gmj daemon` instead (or Docker)."
        cur = _run(["crontab", "-l"], capture_output=True, text=True).stdout
        keep = [l for l in cur.splitlines() if MARK not in l]
        new = "\n".join(keep + c["lines"]) + "\n"
        _run(["crontab", "-"], input=new, text=True, check=True)
        msg = "cron entries installed:\n  " + "\n  ".join(c["lines"])
    else:
        for path, body in c["wrappers"].items():
            path.write_text(body, encoding="utf-8", newline="")  # the body already ends its lines with CRLF
        for cmd in c["install"]:
            _run(cmd, check=True)
        msg = f"Windows scheduled tasks {' and '.join(repr(task.name) for task in TASKS)} created."
    (settings.data_dir / "schedule.json").write_text(json.dumps({k: c[k] for k in ("method", "daily", "days", "weekly", "timezone")}), encoding="utf-8")
    mode, why = scheduled_apply_mode(settings.get("apply.mode", "dry_run"))
    return (f"{msg}\nWhen: {days_words(c['days'])} at {c['daily']}, weekly review {c['weekly']} ({c['timezone']})"
            f"\nApply mode for scheduled Runs: {mode} (Preferences: apply.mode"
            + (f"; Preferences say assisted, which needs you at the screen)" if why else ")")
            + "\nThe computer must be on (not asleep) at those times; missed runs are not replayed.")


def check(settings) -> tuple[bool, str]:
    """The doctor's schedule check: is it installed, both its tasks, for this folder (the verdict), and when is the
    next Run (its line)? Only reads."""
    if platform.system() == "Windows":
        if not shutil.which("schtasks"):
            return False, "Task Scheduler not available (schtasks not found) → use `gmj daemon` instead"
        method, found = "Task Scheduler", {}
        for task in TASKS:
            row = _task(task.name)
            if row:
                runs = re.search(r'[A-Za-z]:\\[^"]*?\.cmd', row, re.IGNORECASE)
                found[task.kind] = {"next": _csv_fields(row)[2],
                                    "here": str(task.wrapper(settings)).lower() in row.lower(),
                                    "runs": runs.group(0) if runs else row}
    else:
        if not shutil.which("crontab"):
            return False, "crontab not found → use `gmj daemon` instead (or Docker)"
        method, found = "cron", {}
        for kind, line in _cron_entries().items():
            if line:
                runs = re.search(r"cd '([^']*)'", line)
                found[kind] = {"next": _cron_next(line), "here": f"cd '{settings.root}'" in line,
                               "runs": runs.group(1) if runs else line}
    if not found:
        return False, f"not installed → {INSTALL_HINT}"
    elsewhere = [f["runs"] for f in found.values() if not f["here"]]
    if elsewhere:
        return False, (f"installed for another folder ({elsewhere[0]}) → run `uv run gmj schedule install` here "
                       "to point it at this one")
    missing = [task.label for task in TASKS if task.kind not in found]
    if missing:
        return False, f"incomplete (no {' and no '.join(missing)}) → {INSTALL_HINT}"
    return True, (f"installed ({method}): next Run {found['daily']['next']}, "
                  f"next weekly review {found['weekly']['next']}")


def _csv_fields(row: str) -> list[str]:
    """schtasks' CSV fields. Quotes inside a field are not escaped, which only garbles the later fields."""
    return row.strip().removeprefix('"').removesuffix('"').split('","')


def _cron_next(line: str) -> str:
    """When a `minute hour * * weekdays` cron line next runs, in this machine's time."""
    minute, hour, _, _, weekdays = line.split()[:5]
    days = {int(d) % 7 for d in weekdays.split(",")}  # cron: 0 (or 7) = Sunday
    now = datetime.now()
    for ahead in range(8):
        when = datetime.combine(now.date() + timedelta(days=ahead), dtime(int(hour), int(minute)))
        if when > now and (when.weekday() + 1) % 7 in days:
            return f"{when:%Y-%m-%d %H:%M}"
    return "never"


def _task(name: str) -> str | None:
    """Task Scheduler's verbose CSV row for one task, or None when there is no such task."""
    done = _run(["schtasks", "/Query", "/TN", name, "/FO", "CSV", "/V", "/NH"], capture_output=True, timeout=60)
    rows = [r for r in done.stdout.decode("oem", "replace").splitlines() if r.strip()]
    return rows[0] if done.returncode == 0 and rows else None


def _cron_entries() -> dict:
    """This project's cron lines by kind (daily, weekly), None where missing."""
    done = _run(["crontab", "-l"], capture_output=True, text=True, timeout=60)
    ours = [line for line in done.stdout.splitlines() if MARK in line] if done.returncode == 0 else []
    return {task.kind: next((line for line in ours if f" {task.command} " in line), None) for task in TASKS}


def uninstall(settings) -> str:
    c = commands(settings)
    if c["method"] == "cron":
        cur = _run(["crontab", "-l"], capture_output=True, text=True).stdout
        _run(["crontab", "-"], input="\n".join(l for l in cur.splitlines() if MARK not in l) + "\n", text=True)
    else:
        for cmd in c["uninstall"]:
            _run(cmd)
    f = settings.data_dir / "schedule.json"
    if f.exists():
        f.unlink()
    return "schedule removed"


def daemon(settings, run_daily, run_weekly, poll_s: int = 30) -> None:
    """Foreground loop for Docker/servers. Catches up a missed daily run if started late the same day."""
    tz = ZoneInfo(settings.get("schedule.timezone", "America/Sao_Paulo"))
    daily = settings.get("schedule.daily_time", "09:00")
    wday, weekly = settings.get("schedule.weekly_day", "MON"), settings.get("schedule.weekly_time", "08:30")
    days = run_days(settings)
    run_on = {DAYS[d] for d in days.split(",")}
    state_f = settings.data_dir / "daemon_state.json"
    state = json.loads(state_f.read_text()) if state_f.exists() else {}
    (settings.data_dir / "schedule.json").write_text(json.dumps({"method": "gmj daemon", "daily": daily, "days": days,
                                                                      "weekly": f"{wday} {weekly}", "timezone": str(tz)}))
    print(f"gmj daemon running — {days_words(days)} {daily}, weekly {wday} {weekly} ({tz}). Ctrl+C to stop.")
    while True:
        now = datetime.now(tz)
        day = now.date().isoformat()
        if now.weekday() == DAYS[wday] and now.strftime("%H:%M") >= weekly and state.get("weekly") != day:
            state["weekly"] = day
            state_f.write_text(json.dumps(state))
            _safe(run_weekly)
        if now.weekday() in run_on and now.strftime("%H:%M") >= daily and state.get("daily") != day:
            state["daily"] = day
            state_f.write_text(json.dumps(state))
            _safe(run_daily)
        time.sleep(poll_s)


def _safe(fn) -> None:
    try:
        fn()
    except Exception as e:  # keep the daemon alive
        print(f"[gmj daemon] run failed: {type(e).__name__}: {e}", file=sys.stderr)
