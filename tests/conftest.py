import json
import os
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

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
    """A throwaway project: shared config, the example candidate as its profile, and an empty data dir."""
    shutil.copytree(ROOT / "config", tmp_path / "config")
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
