"""Setup creates the missing local files from the shared templates and never overwrites the Candidate's own."""
import shutil
from pathlib import Path

import pytest
import yaml

from give_me_jobs.local_files import create_missing

ROOT = Path(__file__).resolve().parents[1]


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
