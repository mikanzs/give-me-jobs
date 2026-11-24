"""Personal data and personal choices live only in git-ignored locations (ADR-0001)."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from helpers import gmj_in_process, jobs_file

ROOT = Path(__file__).resolve().parents[1]

PERSONAL_PATHS = ["profile/master_profile.yaml", "profile/OPEN_QUESTIONS.md", "CLAUDE.local.md",
                  "config/settings.local.yaml", ".env", "data/tracker.db", "data/applications/Acme/cv.docx"]
LOCAL_RUNTIME_PATHS = [".claude/settings.local.json", ".claude/scheduled_tasks.lock"]  # Claude Code's, per machine
SHARED_PATHS = ["profile.example/master_profile.yaml", "config/settings.yaml", "CLAUDE.md", ".env.example",
                "src/give_me_jobs/config.py", "tests/fixtures/sample_jobs.json", ".claude/commands/daily-run.md",
                ".githooks/pre-commit"]


def _git_env() -> dict:
    """No inherited GIT_* variables (a hook's GIT_INDEX_FILE, say) and no global or system config."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return env


@pytest.mark.skipif(not shutil.which("git"), reason="git is not installed")
def test_ignore_rules_keep_every_personal_location_untracked_and_nothing_shared(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    shutil.copy(ROOT / ".gitignore", repo / ".gitignore")
    for rel in PERSONAL_PATHS + LOCAL_RUNTIME_PATHS + SHARED_PATHS:
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text("x", encoding="utf-8")
    git = ["git", "-c", f"core.excludesFile={tmp_path / 'no-global-excludes'}", "-c", "init.defaultBranch=main",
           "-C", str(repo)]
    subprocess.run(git + ["init", "-q"], check=True, capture_output=True, env=_git_env())
    out = subprocess.run(git + ["check-ignore", "--", *PERSONAL_PATHS, *LOCAL_RUNTIME_PATHS, *SHARED_PATHS],
                         capture_output=True, text=True, env=_git_env())
    assert set(out.stdout.split()) == set(PERSONAL_PATHS + LOCAL_RUNTIME_PATHS)

    subprocess.run(git + ["add", "-A"], check=True, capture_output=True, env=_git_env())  # "stage everything"
    tracked = subprocess.run(git + ["ls-files"], check=True, capture_output=True, text=True, env=_git_env())
    assert set(tracked.stdout.split()) == set(SHARED_PATHS) | {".gitignore"}


def _is_personal(path: str) -> bool:
    return (path.startswith(("profile/", "data/", ".claude/settings.local.json")) or path.split("/")[-1] == ".env"
            or path in ("CLAUDE.local.md", "config/settings.local.yaml")
            or (path.startswith(".claude/") and path.endswith(".lock")))


def _tracked_in_this_checkout() -> dict[str, str] | None:
    """{path: mode} of every file git tracks here, or None when this checkout is not a git repository."""
    if not shutil.which("git"):
        return None
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-s", "-z"], capture_output=True, text=True,
                         encoding="utf-8", env=_git_env())
    if out.returncode != 0:
        return None
    entries = (entry.split("\t", 1) for entry in out.stdout.split("\0") if entry)
    return {path: info.split()[0] for info, path in entries}


def test_this_checkout_tracks_no_personal_path_and_ships_the_commit_guard():
    tracked = _tracked_in_this_checkout()
    if tracked is None:
        pytest.skip("this checkout is not a git repository")
    assert [path for path in tracked if _is_personal(path)] == []
    assert "profile.example/master_profile.yaml" in tracked
    assert tracked.get(".githooks/pre-commit") == "100755"  # executable, or POSIX git skips the hook
    assert ".githooks/commit_guard.py" in tracked


def test_local_preferences_are_layered_over_the_shared_defaults(workspace):
    from give_me_jobs.config import load_settings
    (workspace / "config" / "settings.local.yaml").write_text(
        "apply:\n  mode: assisted\nscoring:\n  apply_threshold: 80\nsearch:\n  queries: [product owner]\n",
        encoding="utf-8")
    s = load_settings(workspace)
    assert s.get("apply.mode") == "assisted" and s.get("scoring.apply_threshold") == 80  # the Candidate's choices
    assert s.get("apply.max_per_day") == 5 and s.get("scoring.review_threshold") == 65  # shared defaults kept
    assert s.get("search.queries") == ["product owner"]  # a list is replaced, not appended to
    assert s.get("search.sources.remotive") is True


def _app(workspace):
    from give_me_jobs.config import load_settings
    from give_me_jobs.pipeline import App
    return App(load_settings(workspace))


def _job(app, company):
    return next(r for r in app.tracker.jobs(where="company=?", params=(company,)))


def test_without_a_personal_fact_bank_prepare_and_apply_ask_for_onboarding(workspace, sample_jobs):
    shutil.rmtree(workspace / "profile")  # a new Candidate: no personal profile yet...
    shutil.copytree(ROOT / "profile.example", workspace / "profile.example")  # ...while the example sits right there
    app = _app(workspace)
    app.ingest(sample_jobs)
    app.evaluate()
    pay = _job(app, "PayLatam")
    for result in (app.prepare(pay["uid"], check_live=False), app.apply(pay["uid"], mode="dry_run")):
        assert result["status"] == "onboarding_needed"
        assert "onboarding needed" in result["detail"]
    assert app.tracker.job(pay["uid"])["stage"] == pay["stage"]  # left as it was, ready for after onboarding
    assert not (workspace / "data" / "applications").exists()  # no CV or cover letter was produced
    assert "Marina" not in app.profile.text  # the example candidate was not used as the Fact bank


def test_the_example_candidate_is_refused_as_a_fact_bank_even_when_configured(workspace, sample_jobs):
    shutil.copytree(ROOT / "profile.example", workspace / "profile.example")
    (workspace / "config" / "settings.local.yaml").write_text(
        "paths:\n  master_profile: profile.example/master_profile.yaml\n  master_cv: profile.example/master_cv.pdf\n",
        encoding="utf-8")
    app = _app(workspace)
    app.ingest(sample_jobs)
    app.evaluate()
    result = app.prepare(_job(app, "PayLatam")["uid"], check_live=False)
    assert result["status"] == "onboarding_needed" and "example" in result["detail"]
    assert "Marina" not in app.profile.text


class RecordingAI:
    """An AI that is always available and records every call; it must never be asked anything here."""
    available = True
    unavailable_reason = None

    def __init__(self):
        self.calls = []

    def complete(self, system, user, **kw):
        self.calls.append(user)
        return "{}"

    def complete_json(self, system, user, **kw):
        self.calls.append(user)
        return {}


def test_without_a_personal_fact_bank_evaluation_refuses_and_jobs_stay_new(workspace, sample_jobs):
    shutil.rmtree(workspace / "profile")
    app = _app(workspace)
    app.llm = RecordingAI()
    app.ingest(sample_jobs)

    result = app.evaluate()

    assert result["status"] == "onboarding_needed" and "onboarding needed" in result["detail"]
    assert result["evaluated"] == 0
    assert {r["stage"] for r in app.tracker.jobs()} == {"new"}  # scored after onboarding, not before
    assert app.llm.calls == []  # nothing was sent to the AI


def _stages(workspace) -> set:
    return {r["stage"] for r in _app(workspace).tracker.jobs()}


def test_without_a_personal_fact_bank_a_run_ends_cleanly_with_the_onboarding_note(workspace, tmp_path):
    shutil.rmtree(workspace / "profile")

    run = gmj_in_process("run-daily", "--from-file", str(jobs_file(tmp_path)))

    assert run.exit_code == 0, run.output  # a scheduled Run ends cleanly
    assert "onboarding needed" in run.output
    report = Path(run.output.strip().splitlines()[-1].removeprefix("report: "))
    assert "onboarding needed" in report.read_text(encoding="utf-8")
    assert _stages(workspace) == {"new"}


def test_without_a_personal_fact_bank_evaluate_and_discover_refuse_to_score(workspace, tmp_path):
    shutil.rmtree(workspace / "profile")
    jobs = str(jobs_file(tmp_path))
    assert gmj_in_process("discover", "--from-file", jobs, "--no-evaluate").exit_code == 0  # finding jobs is fine

    for command in (["evaluate"], ["discover", "--from-file", jobs]):
        refused = gmj_in_process(*command)
        assert refused.exit_code == 1 and "onboarding needed" in refused.output, (command, refused.output)
    assert _stages(workspace) == {"new"}


def test_without_a_personal_fact_bank_the_doctor_says_onboarding_is_needed(workspace):
    shutil.rmtree(workspace / "profile")
    (workspace / "config" / "settings.local.yaml").write_text("llm:\n  provider: none\n", encoding="utf-8")

    doctor = gmj_in_process("doctor")

    assert doctor.exit_code == 0, doctor.output
    [line] = [line for line in doctor.output.splitlines() if line.strip().startswith("Fact bank:")]
    assert "onboarding needed" in line
