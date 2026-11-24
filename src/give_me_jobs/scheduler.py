"""Recurring runs on any PC: cron (Linux/macOS), Task Scheduler (Windows), or a portable built-in daemon (Docker)."""
from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime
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
    root = settings.root
    py = sys.executable
    logs = root / "data" / "logs"
    tz = settings.get("schedule.timezone", "America/Sao_Paulo")
    daily, weekly = settings.get("schedule.daily_time", "09:00"), settings.get("schedule.weekly_time", "08:30")
    wday = settings.get("schedule.weekly_day", "MON")
    dh, dm, dshift = _local_hm(daily, tz)
    wh, wm, wshift = _local_hm(weekly, tz)
    if platform.system() == "Windows":
        # small .cmd wrappers avoid schtasks quoting problems with spaces in paths;
        # UTF-8 mode keeps the log readable instead of the legacy code page
        wrappers = {}
        for name in ("run-daily", "run-weekly"):
            wrappers[root / "data" / f"{name}.cmd"] = (
                f'@echo off\r\nset PYTHONUTF8=1\r\ncd /d "{root}"\r\n'
                f'"{py}" -m give_me_jobs.cli {name} >> "data\\logs\\{name}.log" 2>&1\r\n')
        return {
            "method": "windows-task-scheduler",
            "wrappers": wrappers,
            "install": [
                ["schtasks", "/Create", "/F", "/TN", "give-me-jobs-daily", "/SC", "WEEKLY", "/D", "MON,TUE,WED,THU,FRI",
                 "/ST", f"{dh:02d}:{dm:02d}", "/TR", f'"{root / "data" / "run-daily.cmd"}"'],
                ["schtasks", "/Create", "/F", "/TN", "give-me-jobs-weekly", "/SC", "WEEKLY", "/D", wday,
                 "/ST", f"{wh:02d}:{wm:02d}", "/TR", f'"{root / "data" / "run-weekly.cmd"}"'],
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


def install(settings) -> str:
    (settings.root / "data" / "logs").mkdir(parents=True, exist_ok=True)
    c = commands(settings)
    if c["method"] == "cron":
        if not shutil.which("crontab"):
            return "crontab not found — use `gmj daemon` instead (or Docker)."
        cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
        keep = [l for l in cur.splitlines() if MARK not in l]
        new = "\n".join(keep + c["lines"]) + "\n"
        subprocess.run(["crontab", "-"], input=new, text=True, check=True)
        msg = "cron entries installed:\n  " + "\n  ".join(c["lines"])
    else:
        for path, body in c["wrappers"].items():
            path.write_text(body, encoding="utf-8")
        for cmd in c["install"]:
            subprocess.run(cmd, check=True)
        msg = "Windows scheduled tasks 'give-me-jobs-daily' and 'give-me-jobs-weekly' created."
    (settings.root / "data" / "schedule.json").write_text(json.dumps({k: c[k] for k in ("method", "daily", "weekly", "timezone")}), encoding="utf-8")
    return msg + "\nThe computer must be on (not asleep) at those times; missed runs are not replayed."


def uninstall(settings) -> str:
    c = commands(settings)
    if c["method"] == "cron":
        cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
        subprocess.run(["crontab", "-"], input="\n".join(l for l in cur.splitlines() if MARK not in l) + "\n", text=True)
    else:
        for cmd in c["uninstall"]:
            subprocess.run(cmd)
    f = settings.root / "data" / "schedule.json"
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
    (settings.root / "data" / "schedule.json").write_text(json.dumps({"method": "gmj daemon", "daily": daily,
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
