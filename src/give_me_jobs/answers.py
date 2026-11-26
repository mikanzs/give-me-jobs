"""The Candidate's Application answers file (paths.answers, profile/application_answers.yaml by default): personal and
git-ignored (ADR-0001), so it is the only place an answer is ever saved. Only answers the Candidate typed go in;
an answer that is null is unknown, and a form asking it waits for the Candidate instead of being guessed.

An answer the Candidate keeps for reuse (`gmj answer --remember`, or reuse on the card) is one of them too: it is
saved under the answers to specific questions, which the Preferences page shows and edits."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

import yaml

from .config import EXAMPLE_PROFILE_DIR, Settings
from .textutil import fold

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
        raise NotPersonal(f"Nothing was saved: your Application answers file is the fictional example candidate's "
                          f"({settings.get('paths.answers')}), and it never holds real answers. Use your own instead, "
                          f"profile/application_answers.yaml (setup makes an empty one): which answers file is used "
                          f"is set in your local Preferences, the file config/settings.local.yaml.")
    return file


OLD_REUSE_FILE = "approved_answers.json"
"""In the data folder: where answers kept for reuse were saved before they became Application answers. Still read,
below the answers file, so none is lost; nothing writes to it any more."""


def approved(settings: Settings) -> dict[str, str]:
    """The Candidate's answers to specific questions, by the question as written: those in their Application answers
    and, below them (for a question the answers file doesn't hold), those kept for reuse before. Every form and every
    suggestion reads them here. An unknown (empty) answer isn't one."""
    own = settings.answers.get("approved_answers") if isinstance(settings.answers, dict) else None
    own = own if isinstance(own, dict) else {}
    old = settings.data_dir / OLD_REUSE_FILE
    kept = json.loads(old.read_text(encoding="utf-8")) if old.exists() else {}
    held = {fold(str(question)) for question in own}
    given = {**{q: a for q, a in kept.items() if fold(q) not in held}, **own}
    return {str(q): str(a) for q, a in given.items() if a is not None and str(a).strip()}


def remember(settings: Settings, question: str, answer: str) -> None:
    """Keep this answer for every form that asks the same question: saved among the answers to specific questions,
    replacing the one already given to it (however it is capitalised or spaced). NotPersonal, and nothing saved, when
    the answers file is the fictional example candidate's."""
    file = path(settings)
    text = file.read_text(encoding="utf-8") if file.exists() else ""
    raw = yaml.safe_load(text) if text.strip() else {}
    held = raw.get("approved_answers") if isinstance(raw, dict) else None
    same = next((str(q) for q in (held if isinstance(held, dict) else {}) if fold(str(q)) == fold(question)), question)
    save(settings, {f"approved_answers.{same}": answer})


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
        settings.__dict__.pop("answers", None)  # `settings.answers` reads the file again next time


def _opening_notes(text: str) -> list[str]:
    """The comment lines the file opens with."""
    lines = []
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        lines.append(line)
    return lines
