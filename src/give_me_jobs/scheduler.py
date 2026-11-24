"""Recurring runs on any PC: cron (Linux/macOS), Task Scheduler (Windows), or a portable built-in daemon (Docker)."""
from __future__ import annotations

import json
import platform
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, time as dtime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

MARK = "# give-me-jobs"
DAYS = {"MON": 0, "TUE": 1, "WED": 2, "THU": 3, "FRI": 4, "SAT": 5, "SUN": 6}


def _local_hm(hhmm: str, tz: str) -> tuple[int, int, int]:
    """Convert HH:MM in the configured zone to this machine's local time (returns hour, minute, day shift)."""
    h, m = map(int, hhmm.split(":"))
    now = datetime.now(ZoneInfo(tz))
    target = now.replace(hour=h, minute=m, second=0, microsecond=0)
    local = target.astimezone()
    return local.hour, local.minute, (local.date() - target.date()).days


def commands(settings) -> dict:
    root, data = settings.root, settings.data_dir
    py = sys.executable
    logs = data / "logs"
    tz = settings.get("schedule.timezone", "America/Sao_Paulo")
    daily, weekly = settings.get("schedule.daily_time", "09:00"), settings.get("schedule.weekly_time", "08:30")
    wday = settings.get("schedule.weekly_day", "MON")
    dh, dm, dshift = _local_hm(daily, tz)
    wh, wm, wshift = _local_hm(weekly, tz)
    claude = shutil.which("claude")  # a scheduled task starts without the terminal's PATH: keep what works now
    claude_dir = str(Path(claude).parent) if claude else None
    if platform.system() == "Windows":
        # small .cmd wrappers avoid schtasks quoting problems with spaces in paths. They are saved as UTF-8:
        # code page 65001 lets cmd read accented paths in them, and UTF-8 mode keeps Python's log readable
        wrappers = {}
        for name in ("run-daily", "run-weekly"):
            lines = ["@echo off", "chcp 65001 >nul", "set PYTHONUTF8=1"]
            if claude_dir:
                lines.append(f'set "PATH={claude_dir};%PATH%"')
            lines += [f'cd /d "{root}"', f'"{py}" -m give_me_jobs.cli {name} >> "{logs / name}.log" 2>&1']
            wrappers[data / f"{name}.cmd"] = "\r\n".join(lines) + "\r\n"
        return {
            "method": "windows-task-scheduler",
            "wrappers": wrappers,
            "install": [
                ["schtasks", "/Create", "/F", "/TN", "give-me-jobs-daily", "/SC", "WEEKLY", "/D", "MON,TUE,WED,THU,FRI",
                 "/ST", f"{dh:02d}:{dm:02d}", "/TR", f'"{data / "run-daily.cmd"}"'],
                ["schtasks", "/Create", "/F", "/TN", "give-me-jobs-weekly", "/SC", "WEEKLY", "/D", wday,
                 "/ST", f"{wh:02d}:{wm:02d}", "/TR", f'"{data / "run-weekly.cmd"}"'],
            ],
            "uninstall": [["schtasks", "/Delete", "/F", "/TN", "give-me-jobs-daily"],
                          ["schtasks", "/Delete", "/F", "/TN", "give-me-jobs-weekly"]],
            "daily": f"{daily}", "weekly": f"{wday} {weekly}", "timezone": tz,
        }
    days = ",".join(str((d + 1 + dshift) % 7) for d in range(5))  # cron: 0=Sun
    wd = (DAYS[wday] + 1 + wshift) % 7
    base = f"cd '{root}' && '{py}' -m give_me_jobs.cli"
    lines = [f"{dm} {dh} * * {days} {base} run-daily >> '{logs}/daily.log' 2>&1 {MARK}",
             f"{wm} {wh} * * {wd} {base} run-weekly >> '{logs}/weekly.log' 2>&1 {MARK}"]
    return {"method": "cron", "lines": lines, "daily": daily, "weekly": f"{wday} {weekly}", "timezone": tz}


def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    """Run a scheduler tool found on PATH. Windows would otherwise prefer System32's copy over the PATH order."""
    exe = shutil.which(cmd[0])
    if not exe:
        raise FileNotFoundError(f"{cmd[0]} not found on PATH")
    return subprocess.run([exe, *cmd[1:]], **kw)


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
        msg = "Windows scheduled tasks 'give-me-jobs-daily' and 'give-me-jobs-weekly' created."
    (settings.data_dir / "schedule.json").write_text(json.dumps({k: c[k] for k in ("method", "daily", "weekly", "timezone")}), encoding="utf-8")
    return (f"{msg}\nWhen: weekdays at {c['daily']}, weekly review {c['weekly']} ({c['timezone']})"
            f"\nApply mode for scheduled Runs: {settings.get('apply.mode', 'dry_run')} (Preferences: apply.mode)"
            "\nThe computer must be on (not asleep) at those times; missed runs are not replayed.")


TASKS = {"daily": "give-me-jobs-daily", "weekly": "give-me-jobs-weekly"}
LABELS = {"daily": "weekday Run", "weekly": "weekly review"}
INSTALL_HINT = "run setup again (or: uv run gmj schedule install)"


def status(settings) -> str:
    """The doctor's schedule line: is it installed, for this folder, and when is the next Run? Only reads."""
    if platform.system() == "Windows":
        if not shutil.which("schtasks"):
            return "Task Scheduler not available (schtasks not found) → use `gmj daemon` instead"
        method, found = "Task Scheduler", {}
        for kind, name in TASKS.items():
            row = _task(name)
            if row:
                wrapper = str(settings.data_dir / f"run-{kind}.cmd")
                runs = re.search(r'[A-Za-z]:\\[^"]*?\.cmd', row, re.IGNORECASE)
                found[kind] = {"next": _csv_fields(row)[2], "here": wrapper.lower() in row.lower(),
                               "runs": runs.group(0) if runs else row}
    else:
        if not shutil.which("crontab"):
            return "crontab not found → use `gmj daemon` instead (or Docker)"
        method, found = "cron", {}
        for kind, line in _cron_entries().items():
            if line:
                runs = re.search(r"cd '([^']*)'", line)
                found[kind] = {"next": _cron_next(line), "here": f"cd '{settings.root}'" in line,
                               "runs": runs.group(1) if runs else line}
    if not found:
        return f"not installed → {INSTALL_HINT}"
    elsewhere = [f["runs"] for f in found.values() if not f["here"]]
    if elsewhere:
        return (f"installed for another folder ({elsewhere[0]}) → run `uv run gmj schedule install` here to "
                "point it at this one")
    missing = [LABELS[kind] for kind in TASKS if kind not in found]
    if missing:
        return f"incomplete (no {' and no '.join(missing)}) → {INSTALL_HINT}"
    return f"installed ({method}): next Run {found['daily']['next']}, next weekly review {found['weekly']['next']}"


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
    return {kind: next((line for line in ours if f" run-{kind} " in line), None) for kind in TASKS}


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
    state_f = settings.root / "data" / "daemon_state.json"
    state = json.loads(state_f.read_text()) if state_f.exists() else {}
    (settings.data_dir / "schedule.json").write_text(json.dumps({"method": "gmj daemon", "daily": daily,
                                                                      "weekly": f"{wday} {weekly}", "timezone": str(tz)}))
    print(f"gmj daemon running — weekdays {daily}, weekly {wday} {weekly} ({tz}). Ctrl+C to stop.")
    while True:
        now = datetime.now(tz)
        day = now.date().isoformat()
        if now.weekday() == DAYS[wday] and now.strftime("%H:%M") >= weekly and state.get("weekly") != day:
            state["weekly"] = day
            state_f.write_text(json.dumps(state))
            _safe(run_weekly)
        if now.weekday() < 5 and now.strftime("%H:%M") >= daily and state.get("daily") != day:
            state["daily"] = day
            state_f.write_text(json.dumps(state))
            _safe(run_daily)
        time.sleep(poll_s)


def _safe(fn) -> None:
    try:
        fn()
    except Exception as e:  # keep the daemon alive
        print(f"[gmj daemon] run failed: {type(e).__name__}: {e}", file=sys.stderr)
