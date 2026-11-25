"""The Candidate's Application answers file (paths.answers, profile/application_answers.yaml by default): personal and
git-ignored (ADR-0001), so it is the only place an answer is ever saved. Only answers the Candidate typed go in;
an answer that is null is unknown, and a form asking it waits for the Candidate instead of being guessed."""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

import yaml

from .config import EXAMPLE_PROFILE_DIR, Settings

HEADER = """\
# Your Application answers: what application forms ask again and again. Only you fill these in. An answer that is
# null is unknown: a form that asks it waits for you (`gmj pending`) instead of being guessed. This file is
# git-ignored, so it is never committed. The Job board's Preferences page saves here; you can edit it by hand too.

"""
_saving = threading.Lock()  # one save at a time: each one reads the file, then writes it


class NotPersonal(ValueError):
    """The answers file isn't the Candidate's own, so no answer can be saved to it."""


def path(settings: Settings) -> Path:
    """The Candidate's own answers file; NotPersonal when it is the fictional example candidate's."""
    file = settings.path("answers")
    example = (settings.root / EXAMPLE_PROFILE_DIR).resolve()
    if example == file or example in file.parents:
        raise NotPersonal(f"Your Application answers file is the fictional example candidate's ({EXAMPLE_PROFILE_DIR}/"
                          f"), which never holds real answers: point paths.answers at your own file, such as "
                          f"profile/application_answers.yaml, in config/settings.local.yaml.")
    return file


def save(settings: Settings, answers: dict[str, Any]) -> None:
    """Save these answers to the Candidate's answers file, each by its part of the file and its name ("identity.city"),
    or a whole part ("approved_answers"); None saves an answer as unknown. Every other answer, and the file's
    opening notes, stay as they were."""
    file = path(settings)
    with _saving:
        text = file.read_text(encoding="utf-8") if file.exists() else ""
        raw = yaml.safe_load(text) if text.strip() else {}
        raw = raw if isinstance(raw, dict) else {}
        for key, value in answers.items():
            section, _, name = key.partition(".")  # names may hold dots ("Authorized in the U.S.?"): split once
            if not name:
                raw[section] = value
                continue
            raw[section] = raw[section] if isinstance(raw.get(section), dict) else {}
            raw[section][name] = value
        notes = "".join(line + "\n" for line in _opening_notes(text)) or HEADER
        file.parent.mkdir(parents=True, exist_ok=True)
        temporary = file.with_name(file.name + ".saving")
        temporary.write_text(notes.rstrip("\n") + "\n\n" + yaml.safe_dump(raw, sort_keys=False, allow_unicode=True),
                             encoding="utf-8")
        os.replace(temporary, file)  # never a half-written file, even if the board stops mid-save


def _opening_notes(text: str) -> list[str]:
    """The comment lines the file opens with."""
    lines = []
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        lines.append(line)
    return lines
