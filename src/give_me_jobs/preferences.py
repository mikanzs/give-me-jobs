"""The Candidate's Preferences as the board's Preferences page edits them: what can be changed, how a change is
checked, and where it is saved.

Every change is checked before anything is written, and refused with a plain reason when it would break the next
Run. Saving writes only the Candidate's local Preferences (config/settings.local.yaml, git-ignored, ADR-0001) on
top of the shared defaults (config/settings.yaml), which are only ever read; the Application answers on the page are
saved only to the Candidate's personal answers file (see `answers`). Secrets are never read into a value: the page
learns only whether each one is set or missing."""
from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import dataclass, field as dataclass_field
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from . import answers, llm, scheduler, scoring, wording
from .apply import fields as form_fields
from .config import EXPIRE_AFTER_DAYS, MAX_AGE_DAYS, MAX_PER_DAY, Schedule, Settings, Thresholds, read_settings, write_yaml
from .textutil import fold

LOCAL = Path("config") / "settings.local.yaml"  # the Candidate's own Preferences, inside the workspace
LOCAL_HEADER = """\
# Your Preferences: your own choices, on top of the shared defaults in config/settings.yaml. This file is
# git-ignored, so it is never committed. The Job board's Preferences page saves here; you can edit it by hand too.

"""
MAX_TEXT = 100  # the longest search term or preferred signal, in characters
NOTHING = "There's nothing to save."
CANT_CHANGE = "The Preferences page can't change this."
CONFIRM_AUTO = ("Auto mode submits applications on its own, without asking you, whenever every guard passes. "
                "Confirm that you want this.")
_saving = threading.RLock()  # one save at a time: each one reads the file, then writes it


class Problem(ValueError):
    """Why one value can't be saved, in plain words."""


class Refused(Exception):
    """A change the Preferences can't take. Nothing was saved; each problem says why, in plain words."""

    def __init__(self, problems: list[dict], confirm: str | None = None):
        self.problems, self.confirm = problems, confirm
        super().__init__(" ".join(p["reason"] for p in problems))

    def body(self) -> dict:
        """The refusal as the page reads it: the reasons, per field, and what to confirm, if that is all it takes."""
        return {"error": str(self), "problems": self.problems, **({"confirm": self.confirm} if self.confirm else {})}


@dataclass(frozen=True)
class Field:
    """One Preference on the page: its handle there, the setting it is stored as, how the page shows it, and the
    values it takes."""
    key: str
    setting: str
    label: str
    kind: str  # lines | number | choice | toggle | days | time | zone | companies | address; groups: switches | points
    default: Any = None
    help: str = ""
    low: int | None = None  # number: the smallest value; lines: the fewest entries
    high: int | None = None  # number: the largest value; lines: the most entries
    invert: bool = False  # the page shows the opposite of the stored setting (show the browser = not headless)
    options: tuple[tuple[str, str], ...] = ()  # choice, days, a group: (value or member, what the Candidate reads)
    link: tuple[str, str] | None = None  # a guide the field links to: (what the Candidate reads, the board's address)
    means: tuple[tuple[str, str], ...] = ()  # choice: (value, what choosing it does, in full), shown under the field

    def read(self, settings: Settings) -> Any:
        if self.kind in GROUPS:  # one value per member, each stored as its own setting
            return {k: GROUPS[self.kind][1](settings.get(f"{self.setting}.{k}", (self.default or {}).get(k)))
                    for k, _ in self.options}
        if self.kind == "companies":  # the Candidate's own list, or else the shared watchlist
            return [{k: str(c.get(k, "")) for k in ("name", "ats", "token")} for c in settings.companies]
        value = settings.get(self.setting, self.default)
        if self.kind == "address":
            return value or ""
        if self.kind in ("lines", "days"):  # a list, even when the file says otherwise (edited by hand)
            return [str(v) for v in value] if isinstance(value, list) else list(self.default or [])
        return (not value) if self.invert else value

    def shown(self, settings: Settings) -> dict:
        out = {"key": self.key, "label": self.label, "kind": self.kind, "value": self.read(settings)}
        if self.help:
            out["help"] = self.help
        if self.low is not None:
            out["min"], out["max"] = self.low, self.high
        if self.options:
            means = dict(self.means)
            out["options"] = [{"key": k, "label": label, **({"means": means[k]} if k in means else {})}
                              for k, label in self.options]
        if self.link:
            out["link"] = {"label": self.link[0], "href": self.link[1]}
        return out

    def check(self, value: Any, current: Any) -> dict[str, Any]:
        """The settings to store for this value, by dotted key, or Problem saying why it can't be. `current` is
        the field's value now: a group changes only the members the value names."""
        if self.kind in GROUPS:
            return {f"{self.setting}.{k}": v for k, v in GROUPS[self.kind][0](self, value, current).items()}
        stored = CHECKS[self.kind](self, value)
        return {self.setting: (not stored) if self.invert else stored}


def _number(f: Field, value: Any) -> int:
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or not f.low <= value <= f.high:
        raise Problem(f"{f.label}: enter a whole number from {f.low} to {f.high}.")
    return value


def _lines(f: Field, value: Any) -> list[str]:
    if isinstance(value, str):
        value = value.splitlines()
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise Problem(f"{f.label}: enter one per line.")
    kept: list[str] = []
    for line in (" ".join(v.split()) for v in value):
        if line and line.casefold() not in {k.casefold() for k in kept}:
            kept.append(line)
    if len(kept) < (f.low or 0):
        raise Problem(f"{f.label}: enter at least one.")
    if len(kept) > f.high:
        raise Problem(f"{f.label}: enter at most {f.high}.")
    if any(len(line) > MAX_TEXT for line in kept):
        raise Problem(f"{f.label}: keep each one under {MAX_TEXT} characters.")
    return kept


def _choice(f: Field, value: Any) -> str:
    if value not in {k for k, _ in f.options}:
        raise Problem(f"{f.label}: choose one of {_listed([label for _, label in f.options])}.")
    return value


def _toggle(f: Field, value: Any) -> bool:
    if not isinstance(value, bool):
        raise Problem(f"{f.label}: choose yes or no.")
    return value


def _days(f: Field, value: Any) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise Problem(f"{f.label}: choose days of the week.")
    chosen = {v.strip().upper() for v in value}
    if not chosen:
        raise Problem(f"{f.label}: choose at least one day.")
    if not chosen <= set(scheduler.DAYS):
        raise Problem(f"{f.label}: choose days of the week.")
    return [day for day in scheduler.DAYS if day in chosen]  # in week order


TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")


def _time(f: Field, value: Any) -> str:
    found = TIME.fullmatch(value.strip()) if isinstance(value, str) else None
    if not found:
        raise Problem(f"{f.label}: enter a time such as 09:00 (24-hour clock).")
    return f"{int(found.group(1)):02d}:{found.group(2)}"


ZONE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_+-]*(/[A-Za-z0-9_+-]+){0,2}")


def _zone(f: Field, value: Any) -> str:
    name = value.strip() if isinstance(value, str) else ""
    try:
        if not ZONE_NAME.fullmatch(name):
            raise ValueError(name)
        ZoneInfo(name)
    except (ValueError, LookupError):  # ZoneInfoNotFoundError is a LookupError
        raise Problem(f"{f.label}: enter a time zone name such as America/Sao_Paulo.") from None
    return name


BOARD_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
MAX_COMPANIES = 300


def _companies(f: Field, value: Any) -> list[dict]:
    systems = dict(f.options)
    incomplete = Problem(f"{f.label}: give each company its name, its hiring system and its board name.")
    if not isinstance(value, list):
        raise incomplete
    kept: list[dict] = []
    for company in value:
        if not isinstance(company, dict) or not all(isinstance(company.get(k), str) for k in ("name", "ats", "token")):
            raise incomplete
        name, ats, token = " ".join(company["name"].split()), company["ats"].strip(), company["token"].strip()
        if not name or not ats or not token:
            raise incomplete
        if len(name) > MAX_TEXT:
            raise Problem(f"{f.label}: keep each name under {MAX_TEXT} characters.")
        if ats not in systems:
            raise Problem(f"{f.label}: the hiring system of {name} must be {_listed(list(systems.values()))}.")
        if not BOARD_NAME.fullmatch(token):
            raise Problem(f"{f.label}: the board name of {name} is the last part of its job board's address, such "
                          f"as gitlab for boards.greenhouse.io/gitlab.")
        if not any((c["ats"], c["token"].casefold()) == (ats, token.casefold()) for c in kept):
            kept.append({"name": name, "ats": ats, "token": token})
    if len(kept) > MAX_COMPANIES:
        raise Problem(f"{f.label}: watch at most {MAX_COMPANIES} companies.")
    return kept


ADDRESS = re.compile(r"https?://[^\s/?#]+[^\s]*", re.IGNORECASE)


def _address(f: Field, value: Any) -> str | None:
    """A web address, or None for none."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str) or len(value.strip()) > 200 or not ADDRESS.fullmatch(value.strip()):
        raise Problem(f"{f.label}: enter an address that starts with http:// or https://, such as "
                      f"http://localhost:11434/v1.")
    return value.strip()


MAX_ANSWER = 300  # the longest one-line Application answer, in characters
MAX_LONG_ANSWER = 3000  # the longest answer to a specific question, in characters
MOST_YEARS = 60


def _typed(value: Any) -> str | None:
    """Text the Candidate typed, without the spaces around it; None (unknown) when nothing was typed."""
    return (value.strip() or None) if isinstance(value, str) else None


def _answer(f: Field, value: Any) -> str | None:
    if value is not None and not isinstance(value, str):
        raise Problem(f"{f.label}: type your answer, or leave it empty.")
    typed = _typed(value)
    if typed and ("\n" in typed or "\r" in typed):
        raise Problem(f"{f.label}: keep your answer on one line.")
    if typed and len(typed) > MAX_ANSWER:
        raise Problem(f"{f.label}: keep your answer under {MAX_ANSWER} characters.")
    return typed


def _yes_no(f: Field, value: Any) -> bool | None:
    if value is not None and not isinstance(value, bool):
        raise Problem(f"{f.label}: choose yes, no, or not answered yet.")
    return value


def _years(f: Field, value: Any) -> int | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MOST_YEARS:
        raise Problem(f"{f.label}: enter a whole number of years from 0 to {MOST_YEARS}, or leave it empty.")
    return value


MOST_PER_YEAR = 100_000_000
CURRENCY = re.compile(r"[A-Za-z]{3}")


def _amount(f: Field, value: Any) -> int | None:
    """A whole amount per year, or None for unknown."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MOST_PER_YEAR:
        raise Problem(f"{f.label}: enter a whole number per year, without dots or commas, or leave it empty.")
    return value


def _currency(f: Field, value: Any) -> str | None:
    """A currency's three-letter code (USD, BRL), or None for unknown."""
    typed = _typed(value)
    if typed is None and (value is None or isinstance(value, str)):
        return None
    if not isinstance(typed, str) or not CURRENCY.fullmatch(typed):
        raise Problem(f"{f.label}: enter its three-letter code, or leave it empty.")
    return typed.upper()


WEB_ADDRESS = re.compile(r"https?://[^\s/?#.]+\.[^\s/?#]+[^\s]*", re.IGNORECASE)


def _web_address(f: Field, value: Any) -> str | None:
    """A full web address, or None for none."""
    typed = _answer(f, value)
    if typed is not None and not WEB_ADDRESS.fullmatch(typed):
        raise Problem(f"{f.label}: enter the whole address as your browser shows it (it starts with https), or leave it empty.")
    return typed


def _licences(f: Field, value: Any) -> dict[str, bool]:
    """Licences and certifications, by name, and whether the Candidate holds each one."""
    incomplete = Problem(f"{f.label}: give each one its name, and say whether you hold it.")
    if not isinstance(value, list):
        raise incomplete
    kept: dict[str, bool] = {}
    for licence in value:
        name = _typed(licence.get("name")) if isinstance(licence, dict) else None
        if not name or not isinstance(licence.get("holds"), bool):
            raise incomplete
        if len(name) > MAX_TEXT or "\n" in name:
            raise Problem(f"{f.label}: keep each name on one line, under {MAX_TEXT} characters.")
        if name.casefold() not in {k.casefold() for k in kept}:
            kept[name] = licence["holds"]
    return kept


def _approved(f: Field, value: Any) -> dict[str, str]:
    """Answers to specific questions, by the question exactly as a form asks it."""
    incomplete = Problem(f"{f.label}: give each question its answer, or remove it.")
    if not isinstance(value, list):
        raise incomplete
    kept: dict[str, str] = {}
    for item in value:
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in ("question", "answer")):
            raise incomplete
        question, answer = _typed(item["question"]), _typed(item["answer"].replace("\r\n", "\n"))
        if not question or not answer:
            raise incomplete
        if "\n" in question or len(question) > MAX_ANSWER:
            raise Problem(f"{f.label}: keep each question on one line, under {MAX_ANSWER} characters.")
        if len(answer) > MAX_LONG_ANSWER:
            raise Problem(f"{f.label}: keep each answer under {MAX_LONG_ANSWER} characters.")
        if fold(question) not in {fold(k) for k in kept}:  # forms are matched on the question, folded
            kept[question] = answer
    return kept


CHECKS = {"lines": _lines, "number": _number, "choice": _choice, "toggle": _toggle, "days": _days, "time": _time,
          "zone": _zone, "companies": _companies, "address": _address,
          "answer": _answer, "yes_no": _yes_no, "years": _years, "licences": _licences,
          "approved": _approved,  # job-board 11: Application answers
          "level": _answer, "amount": _amount, "currency": _currency, "web_address": _web_address}  # board-design 07


def _switches(f: Field, value: Any, current: dict) -> dict[str, bool]:
    """Members turned on or off; at least one stays on."""
    if not isinstance(value, dict) or not all(isinstance(v, bool) for v in value.values()):
        raise Problem(f"{f.label}: turn each source on or off.")
    if not set(value) <= {k for k, _ in f.options}:
        raise Problem(f"{f.label}: choose from the sources listed.")
    if not any({**current, **value}.values()):
        raise Problem(f"{f.label}: keep at least one source on.")
    return value


def _points(f: Field, value: Any, current: dict) -> dict[str, int]:
    """Members given whole points from 0 to 100; all of them together add up to 100."""
    if not isinstance(value, dict):
        raise Problem(f"{f.label}: give each part a whole number of points from 0 to 100.")
    if not set(value) <= {k for k, _ in f.options}:
        raise Problem(f"{f.label}: choose from the parts of the Fit score listed.")
    given = {}
    for k, v in value.items():
        v = int(v) if isinstance(v, float) and v.is_integer() else v
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 100:
            raise Problem(f"{f.label}: give each part a whole number of points from 0 to 100.")
        given[k] = v
    after = {k: v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0
             for k, v in {**current, **given}.items()}
    if sum(after.values()) != 100:
        raise Problem(f"{f.label}: they add up to {sum(after.values()):g}; make them add up to 100.")
    return given


GROUPS = {"switches": (_switches, bool), "points": (_points, lambda v: v)}  # kind -> (check, a stored member read)


def _listed(words: list[str]) -> str:
    return ", ".join(words[:-1]) + " or " + words[-1] if len(words) > 1 else "".join(words)


APPLY_MODES = tuple((mode, wording.apply_mode(mode)) for mode in ("dry_run", "assisted", "auto"))
APPLY_MODE_MEANS = (  # what each Apply mode does, in full under the field: a short name alone fits a phone (board-design 06)
    ("dry_run", "Fills in the forms and captures them, never submits."),
    ("assisted", "Fills in the forms, and you confirm each submit."),
    ("auto", "Submits when every guard passes."))
WEEK = tuple(scheduler.DAY_NAMES.items())  # (day as Task Scheduler names it, the day's name)
SOURCES = (("company_boards", "Companies to watch, on their own job boards"),
           *((site, wording.source(site)) for site in wording.JOB_SITES),
           ("linkedin_alert_emails", "Your LinkedIn job-alert emails"))
AI_OPTIONS = tuple((name, option.label) for name, option in llm.PROVIDERS.items())
HIRING_SYSTEMS = tuple((system, wording.source(system)) for system in wording.HIRING_SYSTEMS)

SECTIONS: list[tuple[str, str, list[Field]]] = [  # (key, name, fields), in the page's order
    ("search", "Search", [
        Field("queries", "search.queries", "Search terms", "lines", [],
              "One per line. Job sites that take a search term are searched for each.", 1, 30),
        Field("sources", "search.sources", "Where to search", "switches",
              {"company_boards": True, "linkedin_alert_emails": True}, options=SOURCES,
              link=(wording.MANUAL_SITES_GUIDE, wording.MANUAL_SITES_ADDRESS)),
        Field("companies", "search.companies", "Companies to watch", "companies",
              help="Each company's own job board: its hiring system, and the board name at the end of the board's "
                   "address (gitlab for boards.greenhouse.io/gitlab). Once saved, your list replaces the shared "
                   "watchlist: only the companies here are watched, and companies added to the shared list later "
                   "aren't, unless you add them here.", options=HIRING_SYSTEMS),
        Field("max_age_days", "search.max_age_days", "Freshness: oldest posting to consider (days)", "number",
              MAX_AGE_DAYS,
              "Older postings are filtered out, unless the posting has no date.", 1, 365),
        Field("expire_after_days", "search.expire_after_days", "Close Jobs not applied to after (days)", "number",
              EXPIRE_AFTER_DAYS,
              "Each Run closes a Job you haven't applied to once its posting is older than this, as Expired. "
              "You can move it back from Closed.", 7, 365),
        Field("apply_threshold", "scoring.apply_threshold", "Qualified at a Fit score of at least", "number",
              Thresholds().apply, "Only Qualified Jobs are applied to.", 0, 100),
        Field("review_threshold", "scoring.review_threshold", "Review queue at a Fit score of at least", "number",
              Thresholds().review, "Below this a Job is a low fit.", 0, 100),
        Field("heuristic_prefilter", "scoring.heuristic_prefilter",
              "Ask the AI only from a rules-based score of at least", "number", Thresholds().prefilter,
              "Saves AI usage: Jobs under this are scored without the AI.", 0, 100),
    ]),
    ("applying", "Applying", [
        Field("mode", "apply.mode", "Apply mode", "choice", "dry_run", options=APPLY_MODES, means=APPLY_MODE_MEANS),
        Field("max_per_day", "apply.max_per_day", "Most applications submitted per day", "number", MAX_PER_DAY,
              "Counts submissions in auto mode.", 1, 50),
        Field("show_browser", "apply.headless", "Show the browser while applying", "toggle", True,
              "Assisted mode always shows it.", invert=True),
    ]),
    ("schedule", "Schedule", [
        Field("days", "schedule.days", "Run days", "days", list(Schedule().days), options=WEEK),
        Field("daily_time", "schedule.daily_time", "Run time", "time", Schedule().daily_time,
              "24-hour clock, such as 09:00."),
        Field("weekly_day", "schedule.weekly_day", "Weekly review day", "choice", Schedule().weekly_day,
              options=WEEK),
        Field("weekly_time", "schedule.weekly_time", "Weekly review time", "time", Schedule().weekly_time,
              "24-hour clock, such as 08:30."),
        Field("timezone", "schedule.timezone", "Time zone", "zone", Schedule().timezone,
              "The times above are in this time zone, such as America/Sao_Paulo."),
    ]),
    ("fit", "Fit score", [
        Field("weights", "scoring.fit.weights", "Fit weights", "points", options=tuple(scoring.LABELS.items()),
              help="The most points each part of the Fit score can earn; together they add up to 100."),
        Field("preferred_signals", "scoring.fit.preferred_signals", "Preferred industries and signals", "lines", [],
              f"One per line, in your own words, such as fintech or B2B. A Job whose posting mentions them earns "
              f"the points for {scoring.LABELS['company_strategy']}.", 0, 30),
    ]),
    ("email", "Email monitor", [
        Field("enabled", "monitor.email_enabled", "Read confirmations and Responses from your email", "toggle",
              False, "Read only, never sent from. It signs in with the email address and app password in the .env "
                     "file (see Secrets below)."),
    ]),
    ("ai", "AI", [
        Field("provider", "llm.provider", "AI option", "choice", "none", options=AI_OPTIONS),
        Field("base_url", "llm.base_url", "AI server address", "address",
              help="Only for a local model or another AI server, such as http://localhost:11434/v1 for Ollama."),
    ]),
]


# ---------------------------------------------------------------- job-board 11: the Application answers
def _as_written(value: Any) -> str | None:
    """An answer as text, the way the file says it (an answer written by hand may be a date, a number, yes or no)."""
    if value is None or isinstance(value, str):
        return value
    return ("Yes" if value else "No") if isinstance(value, bool) else str(value)


@dataclass(frozen=True)
class Answer(Field):
    """One Application answer on the Preferences page: read from, and saved to, the Candidate's personal answers
    file, never their Preferences. It stays unknown (null) until the Candidate types a value; a sensitive one is
    marked, and never has a default or a suggestion."""
    group: str = ""  # the part of the answers file it belongs to, as the Candidate reads it
    sensitive: bool = False
    required: bool = False  # most forms ask it: setup isn't finished while it is unknown (never a sensitive one)
    short: bool = False  # a short answer: two sit side by side on a wide screen

    def read(self, settings: Settings) -> Any:
        section, _, name = self.setting.partition(".")
        node = settings.answers.get(section) if isinstance(settings.answers, dict) else None
        value = (node.get(name) if isinstance(node, dict) else None) if name else node
        if self.kind == "licences":
            return [{"name": str(k), "holds": v if isinstance(v, bool) else None}
                    for k, v in (value.items() if isinstance(value, dict) else [])]
        if self.kind == "approved":
            return [{"question": str(k), "answer": _as_written(v)}
                    for k, v in (value.items() if isinstance(value, dict) else [])]
        if self.kind == "yes_no" and isinstance(value, bool):
            return value
        if self.kind in ("years", "amount") and isinstance(value, int) and not isinstance(value, bool):
            return value
        return _as_written(value)

    def shown(self, settings: Settings) -> dict:
        out = {**super().shown(settings), "group": self.group, "sensitive": self.sensitive, "required": self.required,
               **({"short": True} if self.short else {})}
        if self.kind == "approved":  # each question is sensitive or not by the classification that fills forms
            out["sensitive_questions"] = [a["question"] for a in out["value"] if form_fields.sensitive(a["question"])]
        return out


REQUIRED_ANSWERS = {f"identity.{name}" for name in ("country", "state", "city", "timezone", "current_company",
                                                    "current_title")}
"""The answers most forms ask (where the Candidate lives, and their current role): setup isn't finished while one is
unknown. Every other answer is optional, and a sensitive one is never required: left unknown, a form asking it
waits for the Candidate as a Pending question."""

FROM_THE_CV = {"identity.linkedin_url": "linkedin"}
"""Answers a form takes from the CV's contact details (the Fact bank's `contact`) while they are empty: such an
answer isn't unknown when the CV holds it."""


SHORT_ANSWERS = {*(f"identity.{name}" for name in ("preferred_name", "pronouns", "country", "state", "city", "timezone",
                                                   "years_pm_experience", "english_level", "portuguese_level",
                                                   "spanish_level")),
                 "compensation.currency", "compensation.expected_min", "compensation.expected_target"}
"""Answers short enough to sit two to a row on a wide screen."""
LEVELS = tuple((level, level) for level in ("Basic", "Intermediate", "Advanced", "Fluent", "Native"))
"""A language level as forms list it; one written otherwise in the answers file is kept as it is."""


def _answers(group: str, section: str, *fields: tuple, sensitive: bool = False) -> list[Answer]:
    """One part of the answers file: (name, label, kind, help) per answer."""
    return [Answer(f"{section}.{name}", f"{section}.{name}", label, kind, help=help, group=group,
                   sensitive=sensitive, required=not sensitive and f"{section}.{name}" in REQUIRED_ANSWERS,
                   short=f"{section}.{name}" in SHORT_ANSWERS, options=LEVELS if kind == "level" else ())
            for name, label, kind, help in fields]


ANSWERS = [
    *_answers("About you", "identity",
              ("preferred_name", "Preferred name", "answer", "Only if forms should call you something other than "
                                                             "the name on your CV."),
              ("pronouns", "Pronouns", "answer", "As forms should give them."),
              ("country", "Country you live in", "answer", ""), ("state", "State or province", "answer", ""),
              ("city", "City", "answer", ""),
              ("timezone", "Time zone", "answer", "With its UTC offset, such as America/Sao_Paulo (UTC-3)."),
              ("current_company", "Current company", "answer", ""),
              ("current_title", "Current title", "answer", "Exactly as in your CV."),
              ("years_pm_experience", "Years of experience in product", "years",
               "As you would answer a form asking it."),
              ("english_level", "English level", "level", ""),
              ("portuguese_level", "Portuguese level", "level", ""),
              ("spanish_level", "Spanish level", "level", ""),
              ("linkedin_url", "LinkedIn profile address", "web_address",
               "Leave it empty to use the LinkedIn address on your CV."),
              ("github_url", "GitHub address", "web_address", ""),
              ("portfolio_url", "Portfolio or personal website", "web_address", "")),
    *_answers("Work eligibility", "work_eligibility",
              ("authorized_to_work_in_brazil", "Are you authorized to work in Brazil?", "yes_no", ""),
              ("requires_sponsorship_for_brazil", "Do you need visa sponsorship to work in Brazil?", "yes_no", ""),
              ("requires_sponsorship_us_uk_eu", "Do you need visa sponsorship to work in the US, the UK, the EU or "
                                                "Canada?", "yes_no", ""),
              ("nationality", "Nationality", "answer", ""),
              ("willing_to_relocate", "Are you willing to relocate?", "yes_no", ""),
              ("open_to_contractor_pj", "Are you open to working as a contractor (PJ)?", "yes_no", ""),
              ("has_cnpj", "Do you have a CNPJ?", "yes_no", ""),
              ("open_to_eor", "Are you open to an employer of record (EOR)?", "yes_no", ""),
              ("willing_to_travel", "Are you willing to travel?", "yes_no", ""),
              sensitive=True),
    *_answers("Compensation", "compensation",
              ("expected_text", "Expected compensation", "answer", "Exactly as a form should read it."),
              ("brl_expected_text", "Expected compensation in reais (BRL)", "answer", "For forms that ask in reais."),
              ("expected_min", "Minimum expected compensation", "amount",
               "A whole number per year, for forms that ask for a number or a range."),
              ("expected_target", "Target expected compensation", "amount",
               "A whole number per year, for forms that ask for a number or a range."),
              ("currency", "Currency", "currency", "Of the minimum and target, as its three-letter code."),
              sensitive=True),
    *_answers("Availability", "availability",
              ("notice_period", "Notice period", "answer", ""), ("earliest_start", "Earliest start date", "answer", ""),
              ("hours_overlap", "Working hours that overlap the employer's time zone", "answer",
               "Such as: yes, 4 hours with US Eastern. An answer starting with no rules out postings that ask for "
               "it.")),
    *_answers("Consents", "consents",
              ("accept_privacy_policy_to_apply", "Accept an employer's privacy policy when its form requires it to "
                                                 "apply?", "yes_no", ""), sensitive=True),
    Answer("licences_and_certifications", "licences_and_certifications", "Licences and certifications", "licences",
           help="Each one as postings write it (such as PMP), and whether you hold it. The Knockout check counts "
                "only these, never your Fact bank.", group="Licences and certifications"),
    Answer("approved_answers", "approved_answers", "Answers to specific questions", "approved",
           help="The question exactly as the form asks it, and your answer: used whenever a form asks it.",
           group="Answers to specific questions"),
]
SECTIONS.append(("answers", "Application answers", ANSWERS))
ANSWERS_NOTE = ("Saved only in your Application answers file ({file}), on this computer: it is never committed. An "
                "empty answer is unknown: a form that asks it waits for you instead of being guessed.")
FIELDS = {(section, f.key): f for section, _, fields in SECTIONS for f in fields}


SECRETS = (  # (name in the environment file, what the Candidate reads): shown only as set or missing
    ("ANTHROPIC_API_KEY", "Anthropic API key"), ("OPENAI_API_KEY", "API key for an AI server"),
    ("IMAP_USER", "Email monitor address"), ("IMAP_PASSWORD", "Email monitor app password"))
SECRETS_HERE = "Secrets can't be seen or changed from the board: put them in the .env file."


def view(settings: Settings) -> dict:
    """What the Preferences page shows: every section with its fields and their current values, and whether each
    secret is set or missing (never its value)."""
    return {"sections": [{"key": key, "name": name, "fields": [f.shown(settings) for f in fields],
                          **({"note": ANSWERS_NOTE.format(file=settings.get("paths.answers"))} if key == "answers"
                             else {})}
                         for key, name, fields in SECTIONS],
            "secrets": [{"name": label, "state": "set" if is_set else "missing",
                         "where": f"In the .env file, as {name}"} for name, label, is_set in _secrets(settings.root)]}


def _secrets(root: Path) -> list[tuple[str, str, bool]]:
    """Each secret and whether it is set, in this process's environment or in the environment file. The values are
    looked at only to see whether they are empty."""
    in_file: set[str] = set()
    env_file = root / ".env"
    for line in (env_file.read_text(encoding="utf-8", errors="replace").splitlines() if env_file.exists() else []):
        name, has, value = line.strip().partition("=")
        if has and not name.startswith("#") and value.strip().strip('"').strip("'"):
            in_file.add(name.strip())
    return [(name, label, bool(os.environ.get(name)) or name in in_file) for name, label in SECRETS]


@dataclass
class Saved:
    """A saved change: the Preferences as they are now, and what the Candidate should know about it."""
    settings: Settings
    notes: list[str] = dataclass_field(default_factory=list)


def save(settings: Settings, changes: Any, confirm_auto: bool = False) -> Saved:
    """Check a change from the Preferences page ({section: {field: value}}) and save it to the Candidate's local
    Preferences only, and its Application answers to their personal answers file only. Refused (and nothing saved)
    when any value can't be taken."""
    updates, answered = _checked(settings, changes)
    if updates.get("apply.mode") == "auto" and settings.get("apply.mode") != "auto" and confirm_auto is not True:
        raise Refused([{"section": "applying", "key": "mode", "reason": CONFIRM_AUTO}], confirm="auto")
    if answered:
        try:
            answers.path(settings)
        except answers.NotPersonal as e:
            raise Refused([{"section": "answers", "reason": str(e)}]) from None
    with _saving:
        if updates:
            write_local(settings.root / LOCAL, updates)
        if answered:  # Application answers go only to the Candidate's personal answers file
            answers.save(settings, answered)
        saved = read_settings(settings.root)
        notes = _rescheduled(settings, saved) + _key_missing(settings, saved)
    return Saved(saved, notes)


def _key_missing(before: Settings, after: Settings) -> list[str]:
    """When the Candidate just chose an AI option whose key isn't set, where to put it."""
    provider = after.get("llm.provider")
    option = llm.PROVIDERS.get(provider)
    if provider == before.get("llm.provider") or option is None or not option.secret:
        return []
    name, label, is_set = next(s for s in _secrets(after.root) if s[0] == option.secret)
    return [] if is_set else [f"Saved. The {label} is missing: put it in the .env file as {name}."]


SCHEDULE = [f for key, _, fields in SECTIONS if key == "schedule" for f in fields]
NOT_INSTALLED = "Saved. The schedule isn't installed on this computer, so no Run is scheduled yet."
DAEMON = "Saved. The schedule runs in `gmj daemon`: restart it so it uses the new days and times."
NOT_UPDATED = ("Saved, but the schedule on this computer couldn't be updated ({why}). Run setup again, or "
               "`uv run gmj schedule install`.")


def _rescheduled(before: Settings, after: Settings) -> list[str]:
    """When the schedule changed, the scheduled tasks installed again with it, through the scheduler setup uses;
    what the Candidate should know about it. Nothing happens to them otherwise."""
    if [f.read(before) for f in SCHEDULE] == [f.read(after) for f in SCHEDULE]:
        return []
    installed = after.data_dir / "schedule.json"
    if not installed.exists():
        return [NOT_INSTALLED]
    try:
        method = json.loads(installed.read_text(encoding="utf-8")).get("method")
    except (ValueError, AttributeError):
        method = None
    if method == "gmj daemon":
        return [DAEMON]
    try:
        done = scheduler.install(after)
    except (OSError, ValueError, scheduler.subprocess.SubprocessError) as e:
        return [NOT_UPDATED.format(why=f"{type(e).__name__}: {str(e)[:160]}")]
    if done.startswith("crontab not found"):
        return [NOT_UPDATED.format(why="crontab not found")]
    schedule = after.schedule
    when = scheduler.days_words(scheduler.run_days(after))
    runs = "every day" if when == "every day" else f"on {when}"
    weekly = scheduler.DAY_NAMES.get(schedule.weekly_day, schedule.weekly_day)
    return [f"Your schedule on this computer was updated: Runs {runs} at {schedule.daily_time}, and the weekly "
            f"review on {weekly} at {schedule.weekly_time} ({schedule.timezone})."]


def _checked(settings: Settings, changes: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """The settings to write, and the Application answers to save, by dotted key; or Refused with every problem
    found."""
    if not isinstance(changes, dict) or not changes:
        raise Refused([{"reason": NOTHING}])
    problems, updates, answered = [], {}, {}
    for section, values in changes.items():
        if section == "secrets" or not isinstance(values, dict):
            problems.append({"section": section, "reason": SECRETS_HERE if section == "secrets" else CANT_CHANGE})
            continue
        for key, value in values.items():
            f = FIELDS.get((section, key))
            try:
                if f is None:
                    raise Problem(CANT_CHANGE)
                (answered if isinstance(f, Answer) else updates).update(f.check(value, f.read(settings)))
            except Problem as problem:
                problems.append({"section": section, "key": key, "reason": str(problem)})
    problems = problems or _contradictions(settings, updates)
    if problems:
        raise Refused(problems)
    return updates, answered


def _contradictions(settings: Settings, updates: dict[str, Any]) -> list[dict]:
    """Values that are each fine, but can't stand together once the change is saved."""
    problems, after = [], settings.with_changes(updates)
    try:
        t = after.thresholds
    except (TypeError, ValueError):  # a threshold written by hand that isn't a number: nothing to compare
        t = None
    if t and t.review > t.apply:
        problems.append({"section": "search", "key": "review_threshold", "reason":
                         f"The Review queue threshold ({t.review}) can't be above the Qualified threshold "
                         f"({t.apply})."})
    elif t and t.prefilter > t.review:
        problems.append({"section": "search", "key": "heuristic_prefilter", "reason":
                         f"The threshold for asking the AI ({t.prefilter}) can't be above the Review queue threshold "
                         f"({t.review})."})
    option = llm.PROVIDERS.get(after.get("llm.provider"))
    if (option is not None and option.needs_address and not after.get("llm.base_url")
            and not os.environ.get("OPENAI_BASE_URL")):
        problems.append({"section": "ai", "key": "base_url", "reason": NO_SERVER})
    return problems


NO_SERVER = "AI server address: enter your AI server's address to use a local model or another AI server."


def write_local(path: Path, updates: dict[str, Any]) -> None:
    """The local Preferences with these settings changed; everything else in the file stays as it was. One write at a
    time, whoever writes (the Preferences page, a CV import)."""
    with _saving:
        raw = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}
        raw = raw if isinstance(raw, dict) else {}
        write_yaml(path, LOCAL_HEADER, _offered(Settings(path.parent, raw).with_changes(updates).raw, updates))


def _offered(raw: dict, updates: dict[str, Any]) -> dict:
    """The local Preferences without the switches no longer offered (a source since removed, such as We Work
    Remotely) in each group of switches this change saves; they are ignored when read, and dropped here."""
    for f in FIELDS.values():
        if f.kind == "switches" and any(k.startswith(f"{f.setting}.") for k in updates):
            *parents, name = f.setting.split(".")
            section = raw
            for key in parents:
                section = section.get(key) if isinstance(section, dict) else None
            if isinstance(section, dict) and isinstance(section.get(name), dict):
                offered = {k for k, _ in f.options}
                section[name] = {k: v for k, v in section[name].items() if k in offered}
    return raw
