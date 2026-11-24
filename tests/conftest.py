import ipaddress
import json
import os
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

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


@pytest.fixture()
def workspace(tmp_path, monkeypatch):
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
    path = os.environ.get("PATH", "").split(os.pathsep)
    monkeypatch.setenv("PATH", os.pathsep.join(d for d in path if not (d and shutil.which("claude", path=d))))
    return tmp_path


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
