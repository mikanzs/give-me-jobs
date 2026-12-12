import functools
import ipaddress
import json
import os
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

from helpers import fake_executable

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_PROFILE = ROOT / "profile.example"  # the fictional example candidate every test runs on
PERSONAL_PROFILE = ROOT / "profile"  # the real Candidate's data: no test may open or list it

_PERSONAL = os.path.normcase(str(PERSONAL_PROFILE))
_reads: list[str] | None = None  # set while a test runs


def _refuse_personal_profile(event, args):
    """Audit hook: refuse and record any open/listing of a path inside the personal profile folder."""
    if _reads is None or event not in ("open", "os.listdir", "os.scandir") or not args:
        return
    target = args[0]
    if target is None or isinstance(target, int):
        return
    try:
        path = os.path.normcase(os.path.abspath(os.fsdecode(target)))
    except (TypeError, ValueError):
        return
    if path == _PERSONAL or path.startswith(_PERSONAL + os.sep):
        _reads.append(path)
        raise PermissionError(f"tests must not read the personal profile: {path}")


sys.addaudithook(_refuse_personal_profile)


_network: list[tuple[str, str]] | None = None  # set while a test runs
_RESOLVE_EVENTS = ("socket.getaddrinfo", "socket.gethostbyname")  # args: (host, ...)
_SEND_EVENTS = ("socket.connect", "socket.sendto")  # args: (socket, address)


def _is_loopback(host: str | None) -> bool:
    if host is None or host.lower().rstrip(".") in ("", "localhost"):  # no host: a local bind
        return True
    try:
        return ipaddress.ip_address(host.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def _refuse_real_network(event, args):
    """Audit hook: refuse and record any lookup of, or connection to, an address other than loopback."""
    if _network is None or not args:
        return
    if event in _RESOLVE_EVENTS:
        host = args[0]
    elif event in _SEND_EVENTS and len(args) > 1:
        address = args[1]
        if not isinstance(address, tuple) or not address:
            return  # a local (AF_UNIX) path, not the network
        host = address[0]
    else:
        return
    if isinstance(host, bytes):
        host = os.fsdecode(host)
    if not _is_loopback(host):
        _network.append((host, event))
        raise RuntimeError(f"tests must not make a real network request: {event} {host!r} "
                           f"(use a fake HTTP responder or the loopback address)")


sys.addaudithook(_refuse_real_network)


@pytest.fixture(autouse=True)
def network_requests():
    """Every real network request a test attempts, as (host, audit event), each one refused. Must end empty."""
    global _network
    _network = []
    yield _network
    attempts, _network = _network, None
    assert not attempts, f"the test tried to reach the network: {attempts}"


@pytest.fixture(autouse=True)
def personal_profile_reads():
    """Every attempt a test makes to read the personal profile (each one refused). Must end empty."""
    global _reads
    _reads = []
    yield _reads
    reads, _reads = _reads, None
    assert not reads, f"the test tried to read the personal profile: {reads}"


FAKE_SCHEDULER = r'''
"""Stands in for Task Scheduler's `schtasks` and cron's `crontab`, keeping its state in a JSON file."""
import json, sys
from pathlib import Path

state_file, tool, args = Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
state = json.loads(state_file.read_text(encoding="utf-8"))
state["calls"].append([tool, *args])
upper = [a.upper() for a in args]
out, err, code = "", "", 0


def opt(flag):
    return args[upper.index(flag) + 1] if flag in upper else None


if tool == "schtasks":
    tasks, verb, name = state["tasks"], upper[0] if args else "", opt("/TN")
    if verb == "/CREATE" and name in tasks and "/F" not in upper:
        err, code = "ERROR: Cannot create a file when that file already exists.\n", 1
    elif verb == "/CREATE":
        tasks[name] = {"schedule": opt("/SC"), "days": opt("/D"), "time": opt("/ST"), "run": opt("/TR"),
                       "next_run": f"25/11/2026 {opt('/ST')}:00"}
        out = f'SUCCESS: The scheduled task "{name}" has successfully been created.\n'
    elif verb in ("/QUERY", "/DELETE") and name not in tasks:
        err, code = "ERROR: The system cannot find the file specified.\n", 1
    elif verb == "/QUERY":  # like the real one: verbose CSV whose quotes inside a field are not escaped
        task = tasks[name]
        row = ["FAKE-HOST", "\\" + name, task["next_run"], "Ready", "Interactive only", "N/A", "267011", "fake",
               task["run"], "N/A"] + ["N/A"] * 18
        out = ",".join(f'"{v}"' for v in row) + "\n"
    elif verb == "/DELETE":
        del tasks[name]
        out = f'SUCCESS: The scheduled task "{name}" was successfully deleted.\n'
    else:
        err, code = "ERROR: Invalid argument/option.\n", 1
elif tool == "crontab":
    if args == ["-l"] and state["crontab"] is None:
        err, code = "no crontab for user\n", 1
    elif args == ["-l"]:
        out = state["crontab"]
    elif args == ["-"]:
        state["crontab"] = sys.stdin.read()
    else:
        err, code = "crontab: usage error\n", 1
state_file.write_text(json.dumps(state, indent=1), encoding="utf-8")
sys.stdout.write(out)
sys.stderr.write(err)
sys.exit(code)
'''


class FakeScheduler:
    """Fake `schtasks` and `crontab` first on PATH: no test can ever reach the machine's real scheduler."""

    def __init__(self, folder: Path):
        folder.mkdir()
        self.state_file = folder / "state.json"
        self.state_file.write_text(json.dumps({"tasks": {}, "crontab": None, "calls": []}), encoding="utf-8")
        script = folder / "fake_scheduler.py"
        script.write_text(FAKE_SCHEDULER, encoding="utf-8")
        for tool in ("schtasks", "crontab"):
            fake_executable(folder, tool, script, self.state_file, tool)
        self.folder = folder

    def _state(self) -> dict:
        return json.loads(self.state_file.read_text(encoding="utf-8"))

    def _save(self, state: dict) -> None:
        self.state_file.write_text(json.dumps(state), encoding="utf-8")

    @property
    def tasks(self) -> dict:
        """Task Scheduler's tasks by name: schedule, days, time, run (the command) and next_run."""
        return self._state()["tasks"]

    @property
    def crontab(self) -> str | None:
        return self._state()["crontab"]

    @property
    def calls(self) -> list[list[str]]:
        return self._state()["calls"]

    def add_task(self, name: str, run: str, next_run: str) -> None:
        state = self._state()
        state["tasks"][name] = {"schedule": "WEEKLY", "days": None, "time": None, "run": run, "next_run": next_run}
        self._save(state)

    def set_crontab(self, text: str) -> None:
        state = self._state()
        state["crontab"] = text
        self._save(state)


@pytest.fixture(autouse=True)
def desktop_folder(tmp_path_factory, monkeypatch):
    """Where every desktop shortcut made during a test goes, it and the programs it starts included: a folder the
    test owns, never the Candidate's real Desktop."""
    folder = tmp_path_factory.mktemp("desktop")
    monkeypatch.setenv("GMJ_DESKTOP", str(folder))
    return folder


@pytest.fixture()
def scheduler(tmp_path_factory):
    return FakeScheduler(tmp_path_factory.mktemp("scheduler") / "bin")


@functools.cache
def _path_without_claude(path: str) -> list[str]:
    """The PATH folders that hold no `claude`, worked out once per PATH: looking in every folder for every test cost
    a few hundred stat calls each time."""
    return [d for d in path.split(os.pathsep) if not (d and shutil.which("claude", path=d))]


@pytest.fixture()
def workspace(tmp_path, monkeypatch, scheduler):
    """A throwaway project: shared config, the example candidate as its profile, and an empty data dir.

    No local Preferences are copied, and the "is this job still open?" check is off, so no test depends on the
    machine or the network. A test opts back in with `monitor: {liveness_check: true}` in its Preferences.
    """
    shutil.copytree(ROOT / "config", tmp_path / "config", ignore=shutil.ignore_patterns("settings.local.yaml"))
    defaults = tmp_path / "config" / "settings.yaml"
    raw = yaml.safe_load(defaults.read_text(encoding="utf-8"))
    raw["monitor"]["liveness_check"] = False
    defaults.write_text(yaml.safe_dump(raw, sort_keys=False, allow_unicode=True), encoding="utf-8")
    shutil.copytree(EXAMPLE_PROFILE, tmp_path / "profile")
    (tmp_path / "data").mkdir()
    monkeypatch.setenv("GMJ_HOME", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    # No real Claude Code in tests: drop every PATH folder holding a `claude`; tests that need one add a fake
    path = _path_without_claude(os.environ.get("PATH", ""))
    # No real Task Scheduler or crontab either: the fake scheduler comes first on PATH
    monkeypatch.setenv("PATH", os.pathsep.join([str(scheduler.folder), *path]))
    return tmp_path


@pytest.fixture()
def accented_workspace(workspace, monkeypatch):
    """The throwaway workspace, moved into a folder whose name holds accents and symbols; GMJ_HOME follows it.

    Every AI provider is kept out of reach, so the doctor never calls a real one."""
    root = workspace / "busca de emprego — São Paulo → remoto"
    root.mkdir()
    for part in ("config", "profile", "data"):
        shutil.move(str(workspace / part), str(root / part))
    (root / "config" / "settings.local.yaml").write_text("llm:\n  provider: none\n", encoding="utf-8")
    monkeypatch.setenv("GMJ_HOME", str(root))
    return root


@pytest.fixture()
def app(workspace):
    from give_me_jobs.config import load_settings
    from give_me_jobs.pipeline import App
    return App(load_settings(workspace))


@pytest.fixture()
def sample_jobs():
    from give_me_jobs.models import Job
    data = json.loads((ROOT / "tests" / "fixtures" / "sample_jobs.json").read_text(encoding="utf-8"))
    for d in data:  # keep fixture dates fresh relative to today
        if d.get("external_id") == "old-1":
            d["published_at"] = (date.today() - timedelta(days=40)).isoformat()
        else:
            d["published_at"] = (date.today() - timedelta(days=2)).isoformat()
    return [Job(**d) for d in data]


@pytest.fixture(autouse=True)
def browser_opened(monkeypatch):
    """Every page a test asked the machine's browser to open, recorded instead: no test opens a real browser."""
    import webbrowser
    opened: list[str] = []

    def record(url, *args, **kwargs):
        opened.append(url)
        return True

    for name in ("open", "open_new", "open_new_tab"):
        monkeypatch.setattr(webbrowser, name, record)
    return opened


@pytest.fixture()
def board(workspace):
    """The board for the workspace, served in-process on a free loopback port; a client driving it as the page
    does. No browser is opened."""
    from helpers import serving
    with serving(workspace) as client:
        yield client
