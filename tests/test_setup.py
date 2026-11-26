"""Setup creates the missing local files from the shared templates and never overwrites the Candidate's own.

The setup scripts themselves run as real programs against fake `uv` and `git`, which only record their calls.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from give_me_jobs.local_files import create_missing
from helpers import ROOT, fake_executable, offline

FAKE_TOOL = r'''
"""Records its call; answers with the canned reply for that exact call, if any (else no output, exit code 0)."""
import json, sys
log, replies, call = sys.argv[1], sys.argv[2], sys.argv[3:]
with open(log, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(call) + "\n")
with open(replies, encoding="utf-8") as fh:
    reply = json.load(fh).get(" ".join(call), {})
sys.stdout.write(reply.get("stdout", ""))
sys.exit(reply.get("exit", 0))
'''


def _posix_shell() -> str | None:
    if os.name != "nt":
        return shutil.which("bash")
    git = shutil.which("git")  # Git for Windows ships the bash that runs setup.sh there; this one keeps our PATH order
    for folder in Path(git).resolve().parents if git else []:  # git may be Git\cmd\git.exe or Git\mingw64\bin\git.exe
        if (folder / "usr" / "bin" / "bash.exe").exists():
            return str(folder / "usr" / "bin" / "bash.exe")
    return None


SETUP_SCRIPTS = [
    pytest.param("setup.ps1", marks=pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell setup")),
    pytest.param("setup.sh", marks=pytest.mark.skipif(not _posix_shell(), reason="no POSIX shell")),
]


def run_setup(script: str, folder: Path, replies: dict | None = None,
              **env_vars: str) -> tuple[subprocess.CompletedProcess, list[str]]:
    """Run a copy of the setup script with fake `uv` and `git` first on PATH; return its output and the calls.

    `replies` maps a call ("git config --local user.name") to what the fake prints and its exit code."""
    shutil.copy(ROOT / script, folder / script)
    fakes, log, replies_file = folder / "fake-bin", folder / "calls.jsonl", folder / "replies.json"
    fakes.mkdir()
    (fakes / "fake_tool.py").write_text(FAKE_TOOL, encoding="utf-8")
    replies_file.write_text(json.dumps(replies or {}), encoding="utf-8")
    for tool in ("uv", "git"):
        fake_executable(fakes, tool, fakes / "fake_tool.py", log, replies_file, tool,
                        shell="cmd" if script.endswith(".ps1") else "sh")
    path = [str(fakes), os.environ["PATH"]]
    if script.endswith(".ps1"):
        command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(folder / script)]
    else:
        command = [_posix_shell(), str(folder / script)]
        path.insert(1, str(Path(command[0]).parent))  # the shell's own tools (dirname), after the fakes
    env = {k: v for k, v in os.environ.items() if k not in ("GMJ_SKIP_SCHEDULE", "GMJ_SKIP_SHORTCUT")}
    env = offline({**env, **env_vars, "PATH": os.pathsep.join(path)})
    done = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True, timeout=180)
    calls = [" ".join(json.loads(line)) for line in log.read_text(encoding="utf-8").splitlines()]
    return done, calls


INIT = "uv run --no-sync gmj init"  # the tracker, the baseline ATS check when there is a Fact bank, then the doctor


@pytest.mark.parametrize("script", SETUP_SCRIPTS)
def test_setup_installs_the_schedule_after_the_commit_guard_and_ends_with_gmj_init(script, tmp_path):
    done, calls = run_setup(script, tmp_path)

    assert done.returncode == 0, done.stdout + done.stderr
    guard = calls.index("git config --local core.hooksPath .githooks")
    schedule = calls.index("uv run --no-sync gmj schedule install")
    assert guard < schedule < calls.index(INIT) == len(calls) - 1
    assert calls.count("uv run --no-sync gmj schedule install") == 1


@pytest.mark.parametrize("script", SETUP_SCRIPTS)
def test_setup_installs_from_the_lockfile_without_the_contributors_extras(script, tmp_path):
    done, calls = run_setup(script, tmp_path)

    assert done.returncode == 0, done.stdout + done.stderr
    [sync] = [call for call in calls if call.startswith("uv sync")]
    assert "--locked" in sync.split()
    assert "--extra" not in sync and "--all-extras" not in sync  # pytest is for contributors only


@pytest.mark.parametrize("script", SETUP_SCRIPTS)
def test_setup_leaves_the_schedule_alone_when_told_to_skip_it(script, tmp_path):
    done, calls = run_setup(script, tmp_path, GMJ_SKIP_SCHEDULE="1")

    assert done.returncode == 0, done.stdout + done.stderr
    assert not any("schedule" in call for call in calls)
    assert INIT in calls
    assert "GMJ_SKIP_SCHEDULE" in done.stdout


SHORTCUT = "uv run --no-sync python -m give_me_jobs.board.shortcut ."  # the desktop shortcut to the Job board


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell setup")
def test_setup_on_windows_puts_the_board_shortcut_on_the_desktop_before_gmj_init(tmp_path):
    done, calls = run_setup("setup.ps1", tmp_path)

    assert done.returncode == 0, done.stdout + done.stderr
    assert calls.index("uv run --no-sync gmj schedule install") < calls.index(SHORTCUT) < calls.index(INIT)
    assert calls.count(SHORTCUT) == 1


@pytest.mark.skipif(not _posix_shell(), reason="no POSIX shell")
def test_setup_on_macos_and_linux_makes_no_desktop_shortcut(tmp_path):
    done, calls = run_setup("setup.sh", tmp_path)

    assert done.returncode == 0, done.stdout + done.stderr
    assert not any("shortcut" in call for call in calls)  # `gmj ui` opens the board there


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell setup")
def test_setup_leaves_the_shortcut_alone_when_told_to_skip_it(tmp_path):
    """A second checkout or a git worktree keeps the shortcut opening the folder the Candidate uses."""
    done, calls = run_setup("setup.ps1", tmp_path, GMJ_SKIP_SHORTCUT="1")

    assert done.returncode == 0, done.stdout + done.stderr
    assert not any("shortcut" in call for call in calls)
    assert INIT in calls
    assert "GMJ_SKIP_SHORTCUT" in done.stdout


NO_IDENTITY = {"git config --local user.name": {"exit": 1}, "git config --local user.email": {"exit": 1}}


@pytest.mark.parametrize("script", SETUP_SCRIPTS)
def test_without_a_repo_identity_setup_says_how_to_set_a_no_reply_one_and_carries_on(script, tmp_path):
    done, calls = run_setup(script, tmp_path, replies=NO_IDENTITY)

    assert done.returncode == 0, done.stdout + done.stderr
    assert "git config --local user.email" in done.stdout and "@users.noreply.github.com" in done.stdout
    assert not [call for call in calls if call.startswith("git config") and "user." in call
                and len(call.split()) > 4]  # it never sets an identity itself: that is personal
    assert INIT in calls  # and the rest of setup still ran


@pytest.mark.parametrize("script", SETUP_SCRIPTS)
def test_with_a_repo_identity_setup_shows_it_and_gives_no_advice(script, tmp_path):
    done, _ = run_setup(script, tmp_path, replies={
        "git config --local user.name": {"stdout": "example-dev\n"},
        "git config --local user.email": {"stdout": "12345+example-dev@users.noreply.github.com\n"}})

    assert done.returncode == 0, done.stdout + done.stderr
    assert "example-dev <12345+example-dev@users.noreply.github.com>" in done.stdout
    assert "git config --local user.email" not in done.stdout


@pytest.fixture()
def clone(tmp_path):
    """A fresh clone: only the shared, versioned files, and no personal ones (so no local Preferences either)."""
    shutil.copytree(ROOT / "config", tmp_path / "config", ignore=shutil.ignore_patterns("settings.local.yaml"))
    shutil.copytree(ROOT / "profile.example", tmp_path / "profile.example")
    shutil.copy(ROOT / ".env.example", tmp_path / ".env.example")
    return tmp_path


def test_a_fresh_clone_gets_the_env_file_from_its_template(clone):
    create_missing(clone)
    assert (clone / ".env").read_bytes() == (clone / ".env.example").read_bytes()


def _leaves(node):
    if isinstance(node, dict):
        for value in node.values():
            yield from _leaves(value)
    else:
        yield node


def test_without_a_personal_profile_only_empty_answers_and_the_cover_letter_template_are_created(clone):
    create_missing(clone)
    answers_file = clone / "profile" / "application_answers.yaml"
    answers = yaml.safe_load(answers_file.read_text(encoding="utf-8"))
    assert {"identity", "work_eligibility", "compensation", "availability", "consents"} <= set(answers)
    assert set(_leaves(answers)) == {None}  # every answer unknown, so forms that ask are queued, never guessed
    assert answers["approved_answers"] == {}
    for example_fact in ("Arara Pagamentos", "Curitiba", "Senior Product Manager"):  # nothing of the example person
        assert example_fact not in answers_file.read_text(encoding="utf-8")

    template = (clone / "profile" / "cover_letter_template.md").read_text(encoding="utf-8")
    assert "Dear {company} hiring team," in template and "example candidate" not in template

    assert sorted(p.name for p in (clone / "profile").iterdir()) == ["application_answers.yaml",
                                                                    "cover_letter_template.md"]
    assert not (clone / "profile" / "master_profile.yaml").exists()  # the example is never a real Fact bank


def _snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_rerunning_setup_never_overwrites_personal_files_or_local_preferences(clone):
    personal = {
        ".env": "IMAP_USER=me@example.org\nIMAP_PASSWORD=my own app password\n",
        "config/settings.local.yaml": "apply:\n  mode: assisted\n",
        "profile/master_profile.yaml": "contact:\n  full_name: Someone Real\n",
        "profile/application_answers.yaml": "work_eligibility:\n  authorized_to_work_in_brazil: true\n",
        "profile/cover_letter_template.md": "# My own letter structure\n",
    }
    for rel, text in personal.items():
        (clone / rel).parent.mkdir(parents=True, exist_ok=True)
        (clone / rel).write_text(text, encoding="utf-8")
    before = _snapshot(clone)

    assert create_missing(clone) == []
    assert create_missing(clone) == []
    assert _snapshot(clone) == before


def test_setup_creates_only_the_missing_files_and_a_second_run_changes_nothing(clone):
    (clone / ".env").write_bytes(b"IMAP_USER=me@example.org\n")
    assert create_missing(clone) == [clone / "profile" / "application_answers.yaml",
                                     clone / "profile" / "cover_letter_template.md"]
    after_first_run = _snapshot(clone)
    assert after_first_run[".env"] == b"IMAP_USER=me@example.org\n"

    assert create_missing(clone) == []
    assert _snapshot(clone) == after_first_run


def test_setup_says_what_it_created_and_what_it_kept(clone, capsys):
    from give_me_jobs.local_files import main
    main([str(clone)])
    first = capsys.readouterr().out
    assert "created .env" in first and "created profile/application_answers.yaml" in first
    main([str(clone)])
    assert "created" not in capsys.readouterr().out


def test_answers_go_where_the_local_preferences_put_them(clone):
    (clone / "config" / "settings.local.yaml").write_text(
        "paths:\n  answers: private/answers.yaml\n", encoding="utf-8")
    create_missing(clone)
    assert (clone / "private" / "answers.yaml").exists()
    assert not (clone / "profile" / "application_answers.yaml").exists()
