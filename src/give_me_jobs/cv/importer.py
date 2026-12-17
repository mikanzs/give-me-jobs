"""CV import (spec cv-import): a CV the Candidate uploads on the board, read by the AI into a draft Fact bank, which a
fact check keeps to what the CV's own text holds; the Candidate reviews the draft before it is used.

The fact check is rules only: every title, company, bullet, date, education entry, certification, skill, language
and contact detail of the draft must appear in the CV's text, or it is left out and listed. Titles stay exactly as
written. `verified_equivalents` always starts empty: proving them is the Candidate's work."""
from __future__ import annotations

import json
import re
import secrets
import shutil
import time
from datetime import date
from pathlib import Path

from .. import answers, checks
from ..checks import GENERAL_LIMITS
from ..config import EXAMPLE_PROFILE_DIR, read_settings, write_yaml
from ..llm import LLMUnavailable
from ..preferences import FIELDS, FROM_THE_CV, LOCAL, Problem, write_local
from ..textutil import fold, now_iso, today
from . import ats
from .parse import parse

STATE = "import.json"  # in the import folder: the upload's name, the read's state, and the draft once read
NEEDS_AI = ("Reading your CV needs a working AI option, and yours isn't working yet: choose one in Preferences (AI), "
            "then upload your CV again.")
INTERRUPTED = "The board was closed while your CV was being read. Upload it again."


class Refused(ValueError):
    """An upload that can't be used, with the reason in the Candidate's words; nothing was kept."""


class AskFirst(Refused):
    """An upload that would replace the Candidate's CV and Fact bank once used: nothing was kept until they say so."""


REPLACE = ("Replace your CV? Once you use the new one, your current CV, your Fact bank and the Application answers "
           "your CV states will be overwritten.")


def folder(settings) -> Path:
    """Where an uploaded CV and its draft wait for the Candidate's review (`paths.cv_import`, inside profile/)."""
    return settings.path("cv_import")


def accept(settings, name: str, data: bytes, ai, replace: bool = False) -> None:
    """Keep an uploaded CV as the pending import, ready to be read: only a PDF or Word file within the general file
    limits, that parses and holds text, and only with an AI option that works. When the Candidate already has a CV or
    a Fact bank of their own, only once they said to replace it (`replace`; AskFirst otherwise). A refused one keeps
    nothing and leaves any pending import as it was."""
    shown = Path(name or "").name or "This file"
    ext = Path(shown).suffix.lower().lstrip(".")
    if ext not in GENERAL_LIMITS.formats:
        raise Refused(f"{shown} isn't a CV the agent can read: upload it as a PDF or Word (.docx) file.")
    if len(data) > GENERAL_LIMITS.max_mb * 1024 * 1024:
        raise Refused(f"{shown} is {len(data) / 1024 / 1024:.1f} MB: upload a CV of {GENERAL_LIMITS.max_mb:g} MB "
                      f"or less, the most applicant tracking systems take.")
    if not ai.available:
        raise Refused(NEEDS_AI)
    place = folder(settings)
    place.mkdir(parents=True, exist_ok=True)
    checking = place / f".checking.{ext}"
    checking.write_bytes(data)
    try:
        doc = parse(checking)
        if doc.errors:
            raise Refused(f"{shown} couldn't be read. Save it again as a PDF or Word (.docx) file, then upload that.")
        if not doc.text.strip():
            raise Refused(f"{shown} has no text a system can read (a scanned picture, perhaps). Upload a CV saved "
                          f"from a word processor instead.")
        if not replace and (_has_cv(settings) or settings.onboarding_needed is None):
            raise AskFirst(REPLACE)
    except Refused:
        checking.unlink()
        raise
    _empty(place, keep=checking)  # one pending import at a time: a new upload replaces it
    checking.rename(place / f"upload.{ext}")
    _save(settings, {"id": secrets.token_hex(8), "state": "reading", "name": shown, "file": f"upload.{ext}",
                     "uploaded": now_iso()})


READ_SYSTEM = """You read a job seeker's CV into their Fact bank: the record every application is written from.
Copy, never write: every text you return must appear in the CV word for word (titles exactly as written, bullets
whole, names and numbers unchanged). Leave out anything the CV doesn't say; never add, merge, translate or improve.
Return this JSON object:
{"contact": {"full_name", "first_name", "last_name", "headline", "location", "phone", "email", "linkedin"},
 "pm_start": "YYYY-MM: the start of the earliest product management role, or null",
 "summaries": {"default": "the CV's own summary or profile paragraph"},
 "experience": [{"company", "location", "blurb": "the CV's own line describing the company, if any",
                 "roles": [{"title", "start": "YYYY-MM", "end": "YYYY-MM or present",
                            "bullets": [{"text", "tags": ["a few lowercase topic labels"]}]}]}],
 "education": [{"institution", "degree", "start": "YYYY-MM", "end": "YYYY-MM"}],
 "skills": {"the CV's own group name": ["skill", "..."]},
 "certifications": [{"name", "issuer", "date": "YYYY-MM"}],
 "languages": {"Language": "level as the CV writes it"},
 "place": {"city", "state", "country": "where the person lives, each as the CV writes it"}}
Leave out a field the CV doesn't give."""
READ_USER = "The CV's text:\n<cv>\n{cv}\n</cv>"
READ_TOKENS = 16000  # a whole CV copied word for word, as JSON with tags: well past the usual answer's limit


def read(settings, ai) -> None:
    """The pending import read by the AI into a draft, fact-checked against the CV's text, with the Application
    answers the CV states; its state becomes ready (with the draft, the answers and what was left out) or failed
    (with why). A read overtaken by a newer upload is dropped."""
    state = _state(settings)
    try:
        text = parse(folder(settings) / state["file"]).text
        raw = ai.complete_json(READ_SYSTEM, READ_USER.format(cv=text), max_tokens=READ_TOKENS)
        draft, left_out = fact_check(raw, text)
        found, answers_left_out = answers_from(raw, draft, text)
        done = {"state": "ready", "draft": draft, "answers": found, "left_out": left_out + answers_left_out}
    except ValueError:
        done = {"state": "failed", "error": "Your AI option's answer couldn't be understood. Upload your CV again."}
    except Exception as e:  # the AI is out of service, or something else went wrong: the Candidate can try again
        why = str(e) if isinstance(e, LLMUnavailable) else f"something went wrong ({type(e).__name__})"
        done = {"state": "failed", "error": f"Your CV couldn't be read: {why}. Upload it again."}
    if _state(settings).get("id") == state.get("id"):
        _save(settings, {**state, **done})


LANGUAGES = {"english_level": ("english", "ingles"), "portuguese_level": ("portuguese", "portugues"),
             "spanish_level": ("spanish", "espanhol", "espanol")}  # a language's names, folded, by its answer


def answers_from(raw: dict, draft: dict, cv_text: str) -> tuple[dict, list[dict]]:
    """The Application answers the CV states, by dotted key, and the ones left out. Only where the Candidate lives
    (from the AI's read, `raw`), their current company and title (the role whose end is "present", exactly as
    written), their English, Portuguese and Spanish levels, and their LinkedIn address; never a sensitive one. Each
    passes the fact check (the draft is already checked) and the Application answers' own checks, or is left out."""
    cv, found, left_out = _CVText(cv_text), {}, []
    place = _mapping(raw.get("place") if isinstance(raw, dict) else None)
    for name in ("city", "state", "country"):
        value = place.get(name)
        if value in (None, ""):
            continue
        if cv.holds(value):
            found[f"identity.{name}"] = value
        else:
            left_out.append(_left(FIELDS[("answers", f"identity.{name}")].label, value))
    current_role = next(((e["company"], r["title"]) for e in draft["experience"] for r in e["roles"]
                         if PRESENT.fullmatch(fold(r["end"]))), None)
    if current_role:
        found["identity.current_company"], found["identity.current_title"] = current_role
    for language, level in draft["languages"].items():
        for name, names in LANGUAGES.items():
            if fold(language).strip() in names:
                found[f"identity.{name}"] = level
    link = draft["contact"].get("linkedin")
    if link:
        found["identity.linkedin_url"] = link if re.match(r"https?://", link) else f"https://{link}"
    valid = {}
    for key, value in found.items():
        try:
            valid.update(FIELDS[("answers", key)].check(value, None))
        except Problem:
            left_out.append(_left(FIELDS[("answers", key)].label, value, NOT_AN_ANSWER))
    return valid, left_out


def changes(settings, found: dict) -> list[dict]:
    """The Application answers an import would change, from what to what (`found`: by dotted key). An empty answer
    forms already take from the CV (the LinkedIn address) stays empty: it follows the new CV as it is."""
    given = read_settings(settings.root).answers
    out = []
    for key, new in found.items():
        section, _, name = key.partition(".")
        now = (given.get(section) or {}).get(name) if isinstance(given, dict) else None
        if now != new and not (now is None and key in FROM_THE_CV):
            out.append({"key": key, "label": FIELDS[("answers", key)].label, "current": now, "new": new})
    return out


def status(settings, reading: bool) -> dict:
    """The pending import as the board shows it: none, reading, ready (with the draft and what was left out) or
    failed (with why). A read no one is doing any more (`reading` False: the board was closed) has failed. With it,
    whether the Candidate has a Fact bank of their own (`fact_bank`: the page asks before a new upload then), and
    the CV in use (`current`: its file, since when, and its readability check), when there is one; left out while a
    read goes on, as the page asks again every few seconds then and the CV in use hasn't changed."""
    state = _state(settings)
    if state.get("state") == "reading" and not reading:
        state = {**state, "state": "failed", "error": INTERRUPTED}
    shown = {key: state[key] for key in ("state", "name", "uploaded", "draft", "left_out", "error") if key in state}
    if state.get("state") == "ready":
        shown["answers"] = changes(settings, state.get("answers") or {})
    shown["fact_bank"] = settings.onboarding_needed is None
    return {"state": "none", **shown, **({} if state.get("state") == "reading" else {"current": current(settings)})}


def _has_cv(settings) -> bool:
    """Whether the Candidate has a master CV of their own."""
    cv = settings.path("master_cv")
    return cv.is_file() and not _example(settings, cv)


def current(settings) -> dict | None:
    """The master CV in use: its file name, the day it was last changed, and its readability check; None when there
    is none of the Candidate's own."""
    cv = settings.path("master_cv")
    if not _has_cv(settings):
        return None
    return {"file": cv.name, "since": date.fromtimestamp(cv.stat().st_mtime).isoformat(),
            "readability": checks.readability(cv, ats.parsing_checks(parse(cv)), GENERAL_LIMITS)}


NO_DRAFT = "There is no draft to look over. Upload your CV first."
CANT_USE = ("Your new CV couldn't be put in use: if your CV is open in another program, close it, then try Use this "
            "again. Nothing was changed.")


def use(settings) -> None:
    """Make the draft the Candidate looked over current, all at once: the uploaded CV becomes the master CV, always
    in their profile folder (the previous one there is removed: only the latest CV is kept; a CV kept anywhere else
    is never touched), the draft becomes the Fact bank and the answers it lists are set. Paths that point elsewhere
    for the CV, or at the fictional example candidate, are moved to the profile folder in the local Preferences. When
    any step fails (a file open in another program), every file is put back as it was. Refused when no draft is
    ready."""
    state = _state(settings)
    if state.get("state") != "ready":
        raise Refused(NO_DRAFT)
    upload = folder(settings) / state["file"]
    own = (settings.root / "profile").resolve()
    old_cv = settings.path("master_cv")
    new_cv = own / f"master_cv{upload.suffix}"
    fact_bank = _own(settings, "master_profile", own / "master_profile.yaml")
    answers_file = _own(settings, "answers", own / "application_answers.yaml")
    local = settings.root / LOCAL
    new = {c["key"]: c["new"] for c in changes(settings, state.get("answers") or {})}
    before = {path: path.read_bytes() if path.is_file() else None for path in (new_cv, fact_bank, local, answers_file)}
    try:
        new_cv.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(upload, new_cv)
        write_yaml(fact_bank, FACT_BANK_NOTES.format(day=today(), name=state.get("name", "your CV")), state["draft"])
        moved = {f"paths.{key}": _written(settings, path)
                 for key, path in (("master_cv", new_cv), ("master_profile", fact_bank), ("answers", answers_file))
                 if path != settings.path(key)}
        if moved:
            write_local(local, moved)
        if new:
            answers.save(read_settings(settings.root), new)
    except OSError:
        _put_back(before)
        raise Refused(CANT_USE) from None
    if old_cv != new_cv and _has_cv(settings) and own in old_cv.parents:
        try:
            old_cv.unlink()
        except OSError:  # open in another program: it stays, unused, until the Candidate removes it
            pass
    discard(settings)


def _own(settings, key: str, instead: Path) -> Path:
    """The Candidate's file a path setting names, or `instead` when it names the fictional example candidate's."""
    path = settings.path(key)
    return instead if _example(settings, path) else path


def _put_back(before: dict[Path, bytes | None]) -> None:
    """Files as they were (None: there was none)."""
    for path, data in before.items():
        if data is not None:
            path.write_bytes(data)
        elif path.is_file():
            path.unlink()


def _written(settings, path: Path) -> str:
    """A path as the Preferences hold it: relative to the workspace when it is inside it."""
    try:
        return path.relative_to(settings.root.resolve()).as_posix()
    except ValueError:
        return str(path)


def discard(settings) -> None:
    """Remove the pending import (the upload and its draft); nothing else changes. Refused when there is none."""
    if not _state(settings):
        raise Refused(NO_DRAFT)
    _empty(folder(settings))


def _empty(place: Path, keep: Path | None = None) -> None:
    """The import folder emptied, but for `keep`."""
    for item in place.iterdir():
        if item != keep:
            shutil.rmtree(item) if item.is_dir() else item.unlink()


FACT_BANK_NOTES = """\
# Your Fact bank: the record of your experience everything the agent writes for you comes from. Read from your CV
# ({name}) on {day} and looked over by you on the Job board: every title, company, bullet, date, school,
# certification, skill and contact detail is in your CV word for word. Each bullet's tags are topic labels the agent
# uses to pick bullets for a Job, not claims. This file is git-ignored, so it is never committed.
# verified_equivalents lists terms your CV doesn't spell out but your bullets prove (the list holds the proving
# bullet ids); an empty list means NOT verified.
"""


def _example(settings, path: Path) -> bool:
    """Whether this path is the fictional example candidate's, which is never written to or used as the Candidate's."""
    example = (settings.root / EXAMPLE_PROFILE_DIR).resolve()
    return path == example or example in path.parents


def _state(settings) -> dict:
    """The pending import's state; {} when there is none. On Windows a file being replaced can't be opened for a
    moment (see `_save`): reading it then waits a little, instead of taking a read in progress for no import."""
    file = folder(settings) / STATE
    for _ in range(50):
        try:
            text = file.read_text(encoding="utf-8")
            break
        except PermissionError:
            time.sleep(0.02)
        except OSError:  # no import, or no import folder
            return {}
    else:
        return {}
    try:
        state = json.loads(text)
    except ValueError:
        return {}
    return state if isinstance(state, dict) and state.get("state") else {}


def _save(settings, state: dict) -> None:
    """The import's state, written whole. On Windows a file being read can't be replaced: the board's page may be
    reading it at that moment, so the write waits a little for it."""
    file = folder(settings) / STATE
    temporary = file.with_name(file.name + ".saving")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    for attempt in range(50):
        try:
            temporary.replace(file)
            return
        except PermissionError:
            if attempt == 49:
                raise
            time.sleep(0.02)


NOT_IN_CV = "not in your CV's text"
DATES_NOT_IN_CV = "its dates aren't in your CV's text"
NOT_AN_ANSWER = "can't be an Application answer as your CV writes it"
PRESENT = re.compile(r"\b(present|current|now|today|atual|atualmente|presente|hoje|actualidad|actual)\b")
UNTIL_NOW = re.compile(rf"(?:[-–—]|\bto\b|\bate\b)\s*{PRESENT.pattern}")  # a CV dating a role as current
MONTHS = [  # each month's names a CV may write it with, English, Portuguese and Spanish (folded, 3 letters and full)
    "jan|january|janeiro|enero", "feb|february|fev|fevereiro|febrero", "mar|march|marco|marzo",
    "apr|april|abr|abril", "may|mai|maio|mayo", "jun|june|junho|junio", "jul|july|julho|julio",
    "aug|august|ago|agosto", "sep|sept|september|set|setembro|septiembre", "oct|october|out|outubro|octubre",
    "nov|november|novembro|noviembre", "dec|december|dez|dezembro|dic|diciembre"]


def _plain(text: str) -> str:
    """Text as compared: folded, list marks dropped, every run of spaces and line breaks one space."""
    return re.sub(r"\s+", " ", re.sub(r"[•·●▪]", " ", fold(text))).strip()


NEAR = (30, 60)  # how far before and after a role's title (a school's, a certification's name) its dates are written


def _left(what: str, text, why: str = NOT_IN_CV) -> dict:
    """Something left out of a draft, as the review lists it."""
    return {"what": what, "text": str(text), "why": why}


class _CVText:
    """The CV's own text, and the tests a draft's claim must pass against it."""

    def __init__(self, text: str):
        self.plain = _plain(text)
        self.compact = re.sub(r"[\s\-().]", "", self.plain)  # for phone numbers, however they are spaced

    def _places(self, claim) -> list[re.Match]:
        claim = _plain(str(claim or ""))
        return list(re.finditer(rf"(?<![a-z0-9]){re.escape(claim)}(?![a-z0-9])", self.plain)) if claim else []

    def holds(self, claim) -> bool:
        """Whether the CV's text holds this claim, word for word (case, accents, spacing and line breaks aside)."""
        return bool(self._places(claim))

    def holds_phone(self, phone) -> bool:
        digits = re.sub(r"[\s\-().]", "", fold(str(phone or "")))
        return bool(digits) and digits in self.compact

    def holds_link(self, link) -> bool:
        bare = re.sub(r"^(https?://)?(www\.)?", "", fold(str(link or "")).strip()).rstrip("/")
        return bool(bare) and bare in self.plain

    def dated(self, value, near) -> bool:
        """Whether the CV's text gives this date ("2023-02", "2023" or "present") next to `near` (a role's title, a
        school's or a certification's name: within NEAR of where the CV writes it), in any of the usual ways."""
        before, after = NEAR
        return any(_written_date(value, self.plain[max(0, m.start() - before):m.end() + after])
                   for m in self._places(near))


def _written_date(value, text: str) -> bool:
    """Whether this text gives the date ("2023-02", "2023" or "present") in any of the usual ways."""
    value = fold(str(value or "")).strip()
    if PRESENT.fullmatch(value):
        return UNTIL_NOW.search(text) is not None
    found = re.fullmatch(r"((?:19|20)\d\d)(?:-(\d\d))?", value)
    if not found:
        return False
    year, month = found.group(1), found.group(2)
    if month is None:
        return re.search(rf"(?<!\d){year}(?!\d)", text) is not None
    names = MONTHS[int(month) - 1] if 1 <= int(month) <= 12 else "-"
    written = [rf"\b(?:{names})\.?(?:\s+de)?\s*[,/.\-]?\s*{year}", rf"(?<!\d)0?{int(month)}\s*[/.]\s*{year}",
               rf"{year}\s*[-/.]\s*{month}(?!\d)"]
    return any(re.search(pattern, text) for pattern in written)


def fact_check(raw: dict, cv_text: str) -> tuple[dict, list[dict]]:
    """The draft Fact bank the AI read (`raw`), kept to what the CV's text holds, and what was left out
    ({what, text, why}). Ids are given anew; `verified_equivalents` is empty."""
    cv, left_out = _CVText(cv_text), []

    def leave(what: str, text, why: str = NOT_IN_CV) -> None:
        left_out.append(_left(what, text, why))

    def kept(what: str, value, test=cv.holds) -> bool:
        if value in (None, ""):
            return False
        if test(value):
            return True
        leave(what, value)
        return False

    def kept_date(what: str, entry: dict, key: str, near) -> bool:
        """A school's or certification's date, kept when the CV writes it next to `near`, else left out."""
        if entry.get(key) in (None, ""):
            return False
        if cv.dated(entry[key], near):
            return True
        leave(what, f"{near} ({entry[key]})", DATES_NOT_IN_CV)
        return False

    read = raw if isinstance(raw, dict) else {}
    contact = {}
    for key, value in (_mapping(read.get("contact"))).items():
        test = {"phone": cv.holds_phone, "linkedin": cv.holds_link, "email": cv.holds}.get(key, cv.holds)
        if kept(CONTACT_WORDS.get(key, key.replace("_", " ").capitalize()), value, test):
            contact[key] = value

    experience = []
    for entry in _items(read.get("experience")):
        if not kept("Company", entry.get("company")):
            continue
        company = {"id": f"c{len(experience) + 1}", "company": entry["company"]}
        for key, what in (("location", "Company location"), ("blurb", "Company description")):
            if kept(what, entry.get(key)):
                company[key] = entry[key]
        roles = []
        for role in _items(entry.get("roles")):
            if not kept("Role title", role.get("title")):
                continue
            if not (cv.dated(role.get("start"), role["title"]) and cv.dated(role.get("end"), role["title"])):
                leave("Role", f"{role['title']} ({role.get('start')} – {role.get('end')})", DATES_NOT_IN_CV)
                continue
            rid = f"{company['id']}_r{len(roles) + 1}"
            bullets = [{"id": f"{rid}_b{n}", "tags": [str(t) for t in _list(b.get("tags"))], "text": b["text"]}
                       for n, b in enumerate((b for b in _items(role.get("bullets")) if kept("Bullet", b.get("text"))),
                                             1)]
            roles.append({"id": rid, "title": role["title"], "start": str(role["start"]), "end": str(role["end"]),
                          "bullets": bullets})
        if roles:
            experience.append({**company, "roles": roles})

    education = []
    for entry in _items(read.get("education")):
        if not (kept("School", entry.get("institution")) and kept("Degree", entry.get("degree"))):
            continue
        school = {"institution": entry["institution"], "degree": entry["degree"]}
        for key in ("start", "end"):
            if kept_date("School dates", entry, key, entry["institution"]):
                school[key] = str(entry[key])
        education.append(school)

    certifications = []
    for entry in _items(read.get("certifications")):
        if not kept("Certification", entry.get("name")):
            continue
        cert = {"name": entry["name"]}
        if kept("Certification issuer", entry.get("issuer")):
            cert["issuer"] = entry["issuer"]
        if kept_date("Certification date", entry, "date", entry["name"]):
            cert["date"] = str(entry["date"])
        certifications.append(cert)

    languages = {name: level for name, level in _mapping(read.get("languages")).items()
                 if kept("Language", name) and kept("Language level", level)}
    skills = {}
    for group, items in _mapping(read.get("skills")).items():
        held = [s for s in _list(items) if kept("Skill", s)]
        if held:  # a group the CV doesn't name is no claim to keep: its skills are kept as plain skills
            name = str(group) if kept("Skill group", group) else "Skills"
            skills[name] = [*skills.get(name, []), *held]
    summaries = {key: text for key, text in _mapping(read.get("summaries")).items() if kept("Summary", text)}

    starts = {role["start"] for entry in experience for role in entry["roles"]}
    draft = {"contact": contact}
    if read.get("pm_start") not in (None, ""):
        if str(read["pm_start"]) in starts:
            draft["pm_start"] = str(read["pm_start"])
        else:
            leave("Product experience start", read["pm_start"], "not the start of a role kept from your CV")
    draft.update({"summaries": summaries, "experience": experience, "education": education, "skills": skills,
                  "certifications": certifications, "languages": languages, "verified_equivalents": {}})
    return draft, left_out


CONTACT_WORDS = {"full_name": "Name", "first_name": "First name", "last_name": "Last name", "headline": "Headline",
                 "location": "Location", "phone": "Phone", "email": "Email", "linkedin": "LinkedIn"}


def _mapping(value) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value) -> list:
    return value if isinstance(value, list) else []


def _items(value) -> list[dict]:
    return [item for item in _list(value) if isinstance(item, dict)]
