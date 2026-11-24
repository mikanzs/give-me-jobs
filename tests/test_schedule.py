"""Seam 3: the schedule, through `gmj` run as a real program against the fake Task Scheduler and crontab.

The workspace puts the fake scheduler first on PATH, so no test ever creates a real scheduled task or cron entry.
"""
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, time, timedelta
from pathlib import Path

import pytest

windows_only = pytest.mark.skipif(platform.system() != "Windows", reason="Task Scheduler exists only on Windows")


def gmj(root, *args: str, system: str | None = None) -> subprocess.CompletedProcess:
    """`gmj` in the workspace. With `system`, the same program behaves as if this machine ran that system."""
    if system and system != platform.system():
        launcher = ["-c", f"import platform; platform.system = lambda: {system!r}; "
                          "from give_me_jobs.cli import main; main()"]
    else:
        launcher = ["-m", "give_me_jobs.cli"]
    env = dict(os.environ, GMJ_HOME=str(root), PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, *launcher, *args], cwd=root, env=env, capture_output=True, text=True,
                          encoding="utf-8", timeout=180)


def fake_claude_on_path(folder, monkeypatch):
    """A `claude` executable first on PATH. It is only ever located, never run."""
    folder.mkdir()
    name = "claude.cmd" if os.name == "nt" else "claude"
    (folder / name).write_text("@echo off\r\nexit /b 1\r\n" if os.name == "nt" else "#!/bin/sh\nexit 1\n")
    (folder / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{os.environ['PATH']}{os.pathsep}{folder}")  # last: found, but not first
    return folder


@windows_only
def test_windows_wrappers_put_the_claude_code_found_now_on_their_path(workspace, tmp_path, monkeypatch):
    claude_dir = fake_claude_on_path(tmp_path / "Claude Code bin", monkeypatch)

    done = gmj(workspace, "schedule", "show")

    assert done.returncode == 0, done.stderr
    wrappers = json.loads(done.stdout)["wrappers"]
    assert len(wrappers) == 2
    for body in wrappers.values():
        assert "PYTHONUTF8=1" in body
        [path_line] = [line for line in body.splitlines() if "PATH=" in line]
        assert str(claude_dir) in path_line and "%PATH%" in path_line  # Claude Code's folder, then the usual PATH


def test_cron_lines_run_python_in_utf8_mode_with_the_claude_code_found_now_on_their_path(workspace, tmp_path,
                                                                                          monkeypatch):
    claude_dir = fake_claude_on_path(tmp_path / "Claude Code bin", monkeypatch)

    done = gmj(workspace, "schedule", "show", system="Linux")

    assert done.returncode == 0, done.stderr
    lines = json.loads(done.stdout)["lines"]
    assert len(lines) == 2
    for line in lines:
        command = line.split(" -m give_me_jobs.cli ")[0]  # what the shell sets up before Python starts
        assert "PYTHONUTF8=1" in command
        assert f"PATH='{claude_dir}':\"$PATH\"" in command  # Claude Code's folder, then cron's own PATH


def in_the_machine_zone(root) -> None:
    """Preferences whose schedule zone has this machine's UTC offset, so 09:00 there is 09:00 here."""
    hours, rest = divmod(int(datetime.now().astimezone().utcoffset().total_seconds()), 3600)
    if rest:
        pytest.skip("this machine's UTC offset is not a whole number of hours")
    zone = f"Etc/GMT{-hours:+d}" if hours else "Etc/UTC"  # Etc/GMT+3 is UTC-3
    (root / "config" / "settings.local.yaml").write_text(
        f"schedule:\n  timezone: {zone}\nllm:\n  provider: none\n", encoding="utf-8")


@windows_only
def test_install_twice_leaves_one_weekday_0900_run_and_one_monday_0830_review(workspace, scheduler):
    in_the_machine_zone(workspace)

    for _ in range(2):  # setup runs it again on every re-run
        done = gmj(workspace, "schedule", "install")
        assert done.returncode == 0, done.stderr

    tasks = scheduler.tasks
    assert sorted(tasks) == ["give-me-jobs-daily", "give-me-jobs-weekly"]
    daily, weekly = tasks["give-me-jobs-daily"], tasks["give-me-jobs-weekly"]
    assert (daily["schedule"], daily["days"], daily["time"]) == ("WEEKLY", "MON,TUE,WED,THU,FRI", "09:00")
    assert (weekly["schedule"], weekly["days"], weekly["time"]) == ("WEEKLY", "MON", "08:30")
    assert str(workspace / "data" / "run-daily.cmd") in daily["run"]
    assert str(workspace / "data" / "run-weekly.cmd") in weekly["run"]


def test_install_twice_leaves_one_cron_line_each_and_keeps_the_candidates_own(workspace, scheduler):
    in_the_machine_zone(workspace)
    scheduler.set_crontab("15 7 * * * backup-my-photos\n")

    for _ in range(2):
        done = gmj(workspace, "schedule", "install", system="Linux")
        assert done.returncode == 0, done.stderr

    lines = scheduler.crontab.splitlines()
    assert lines[0] == "15 7 * * * backup-my-photos"
    ours = lines[1:]
    assert len(ours) == 2
    assert ours[0].startswith("0 9 * * 1,2,3,4,5 ") and "run-daily" in ours[0]  # cron counts Sunday as 0
    assert ours[1].startswith("30 8 * * 1 ") and "run-weekly" in ours[1]
    assert all(str(workspace) in line for line in ours)


SYSTEMS = [pytest.param("Windows", marks=windows_only), "Linux"]


@pytest.mark.parametrize("system", SYSTEMS)
def test_install_says_scheduled_runs_apply_in_dry_run(workspace, system):
    done = gmj(workspace, "schedule", "install", system=system)

    assert done.returncode == 0, done.stderr
    assert "Apply mode for scheduled Runs: dry_run" in done.stdout
    assert "--mode" not in gmj(workspace, "schedule", "show", system=system).stdout  # Preferences decide, not the task


@pytest.mark.parametrize("system", SYSTEMS)
def test_with_assisted_preferences_scheduled_runs_still_apply_in_dry_run(workspace, system):
    (workspace / "config" / "settings.local.yaml").write_text("apply:\n  mode: assisted\n", encoding="utf-8")

    done = gmj(workspace, "schedule", "install", system=system)

    assert done.returncode == 0, done.stderr
    assert "Apply mode for scheduled Runs: dry_run" in done.stdout and "assisted" in done.stdout
    shown = gmj(workspace, "schedule", "show", system=system).stdout
    assert "run-daily --scheduled" in shown  # the weekday Run knows nobody is at the screen


def doctor_schedule_line(root, system: str | None = None) -> str:
    (root / "config" / "settings.local.yaml").write_text("llm:\n  provider: none\n", encoding="utf-8")
    done = gmj(root, "doctor", system=system)
    assert done.returncode == 0, done.stderr
    [line] = [line for line in done.stdout.splitlines() if line.strip().startswith("Schedule:")]
    return line


@pytest.mark.parametrize("system", SYSTEMS)
def test_doctor_says_when_the_schedule_is_not_installed(workspace, system):
    line = doctor_schedule_line(workspace, system)

    assert "not installed" in line and "gmj schedule install" in line


@windows_only
def test_doctor_shows_the_next_runs_task_scheduler_has_planned(workspace, scheduler):
    data = workspace / "data"
    scheduler.add_task("give-me-jobs-daily", run=f'"{data / "run-daily.cmd"}"', next_run="25/11/2026 09:00:00")
    scheduler.add_task("give-me-jobs-weekly", run=f'"{data / "run-weekly.cmd"}"', next_run="30/11/2026 08:30:00")

    line = doctor_schedule_line(workspace)

    assert "installed" in line and "not installed" not in line
    assert "next Run 25/11/2026 09:00:00" in line and "next weekly review 30/11/2026 08:30:00" in line
    assert all(call[1].upper() == "/QUERY" for call in scheduler.calls)  # the doctor only reads


def test_doctor_shows_the_next_runs_of_the_cron_lines(workspace, scheduler):
    run = f"cd '{workspace}' && python -m give_me_jobs.cli"
    scheduler.set_crontab(f"0 9 * * 0,1,2,3,4,5,6 {run} run-daily >> daily.log 2>&1 # give-me-jobs\n"
                          f"30 8 * * 1 {run} run-weekly >> weekly.log 2>&1 # give-me-jobs\n")
    now = datetime.now()
    next_daily = now.date() + timedelta(days=0 if now.time() < time(9, 0) else 1)  # every day at 09:00
    days_to_monday = (7 - now.weekday()) % 7 or (0 if now.time() < time(8, 30) else 7)

    line = doctor_schedule_line(workspace, "Linux")

    assert f"next Run {next_daily:%Y-%m-%d} 09:00" in line
    assert f"next weekly review {now.date() + timedelta(days=days_to_monday):%Y-%m-%d} 08:30" in line
    assert all(call == ["crontab", "-l"] for call in scheduler.calls)  # the doctor only reads


@pytest.mark.parametrize("system", SYSTEMS)
def test_after_install_the_doctor_finds_the_schedule_for_this_folder(workspace, system):
    assert gmj(workspace, "schedule", "install", system=system).returncode == 0

    line = doctor_schedule_line(workspace, system)

    assert "installed (" in line and "next Run " in line and "another folder" not in line


def seed(scheduler, system: str, root, kinds=("daily", "weekly")) -> None:
    """The schedule as `gmj schedule install` left it for the checkout at `root`."""
    if system == "Windows":
        for kind in kinds:
            scheduler.add_task(f"give-me-jobs-{kind}", run=f'"{root / "data" / f"run-{kind}.cmd"}"',
                               next_run="25/11/2026 09:00:00")
    else:
        scheduler.set_crontab("".join(f"0 9 * * 1 cd '{root}' && python -m give_me_jobs.cli run-{kind} >> log 2>&1 "
                                      "# give-me-jobs\n" for kind in kinds))


@pytest.mark.parametrize("system", SYSTEMS)
def test_doctor_says_when_the_schedule_runs_another_folder(workspace, scheduler, tmp_path, system):
    other = tmp_path / "an older checkout"
    seed(scheduler, system, other)

    line = doctor_schedule_line(workspace, system)

    assert "another folder" in line and str(other) in line and "gmj schedule install" in line


@pytest.mark.parametrize("system", SYSTEMS)
def test_doctor_says_when_the_weekly_review_is_missing(workspace, scheduler, system):
    seed(scheduler, system, workspace, kinds=("daily",))

    line = doctor_schedule_line(workspace, system)

    assert "incomplete" in line and "weekly review" in line and "gmj schedule install" in line


@windows_only
def test_the_weekly_review_started_by_its_task_logs_readable_utf8_to_the_data_folder(workspace, scheduler):
    root = workspace / "busca de emprego — São Paulo → remoto"
    root.mkdir()
    for part in ("config", "profile", "data"):
        shutil.move(str(workspace / part), str(root / part))
    (root / "config" / "settings.local.yaml").write_text(
        "paths:\n  data_dir: dados do agente\nllm:\n  provider: none\n", encoding="utf-8")
    assert gmj(root, "schedule", "install").returncode == 0

    # What Task Scheduler starts: the task's command, from its default folder, in a console of its own (so with the
    # machine's legacy code page, not this terminal's), with no Python encoding settings
    task = Path(scheduler.tasks["give-me-jobs-weekly"]["run"].strip('"'))
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    env["GMJ_HOME"] = str(root)  # keeps this throwaway run inside the workspace
    subprocess.run([str(task)], cwd=os.environ.get("SystemRoot"), env=env, capture_output=True, timeout=180,
                   creationflags=subprocess.CREATE_NO_WINDOW)

    data = root / "dados do agente"
    log = data / "logs" / "run-weekly.log"
    assert log.exists(), sorted(p.relative_to(root).as_posix() for p in root.rglob("*.log"))
    assert str(data / "reports" / "weekly_") in log.read_bytes().decode("utf-8")  # strict UTF-8, accents intact
