"""The three separate checks shown next to the ATS match and never averaged into its percent: one big risk must not
hide behind a good average. All three are rules-based, so they run with or without an AI.

Stored as the `checks` key of the ATS match explanation (`jobs.ats_explanation`):
  knockout: status (pass | fail | unknown), summary, and items: kind (location | work_authorization | timezone |
    language | on_site_or_relocation | licence_or_certification | minimum_years), quote (the posting's words; for
    location, the Eligibility evidence, or empty), status, answer_key (the Application answer that resolves it,
    dotted, or None), answer (what that answer says, or None) and detail (plain words). Resolved only from the
    Application answers and the Job's Eligibility; minimum years from the years of product experience answered there.
    A failure always reads "likely auto-rejected if this employer set that question"; an unknown names the answer to
    give, in plain words, and where to give it (see `answer_words`).
  title: status (aligned | stretch | mismatch), posting_title, posting_level, your_title (the Fact bank's most
    recent title, as written), your_level, years_required, years and detail.
  readability: status (low | some | high | unchecked: the risk of the CV not being scored), summary, file, limits
    {formats, max_mb, source} and items: name, label, status (pass | warn | fail) and detail. The file limits come
    from outside (`FileLimits`): the general rules by default, an employer system's own when it is known.
Keys are stable for storage and the board; only labels, quotes, summaries and details are shown to the Candidate.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .filters import role as role_filter
from .profile import required_years
from .textutil import fold, sentences

AUTHORIZATION = re.compile(r"\b(?:authori[sz]ed|eligible|legally able|allowed|permitted) to work\b|"
                           r"\bwork (?:authori[sz]ation|permit)\b|\bright to work\b")


def _answer(answers: dict, key: str):
    node = answers
    for part in key.split("."):
        node = node.get(part) if isinstance(node, dict) else None
    return node


def _yes_no(value) -> bool | None:
    """A yes/no Application answer, or None when it is unanswered or doesn't say yes or no."""
    if isinstance(value, bool) or value is None:
        return value
    word = fold(str(value)).strip()
    return True if word.startswith(("yes", "sim", "true")) else False if word.startswith(("no", "nao", "false")) \
        else None


def _shown(value) -> str | None:
    return None if value is None else ("Yes" if value else "No") if isinstance(value, bool) else str(value)


IF_SET = "likely auto-rejected if this employer set that question"
ANSWERS_FILE = "profile/application_answers.yaml"
YEARS_KEY = "identity.years_pm_experience"  # the years of product experience a form's question gets
ANSWER_WORDS = {  # each Application answer a knockout reads, in plain words
    "work_eligibility.authorized_to_work_in_brazil": "whether you are authorized to work in Brazil",
    "work_eligibility.requires_sponsorship_for_brazil": "whether you need visa sponsorship to work in Brazil",
    "work_eligibility.requires_sponsorship_us_uk_eu": "whether you need visa sponsorship to work in the US, the UK, "
                                                      "the EU or Canada",
    "work_eligibility.willing_to_relocate": "whether you are willing to relocate",
    "identity.city": "your city", "identity.timezone": "your time zone, with its UTC offset",
    "availability.hours_overlap": "whether you can work hours that overlap the employer's time zone",
    YEARS_KEY: "your years of experience in product", "licences_and_certifications": "the licences you hold"}


def answer_words(key: str) -> str:
    """An Application answer (its dotted key) in plain words: "whether you are authorized to work in Brazil"."""
    section, _, name = key.partition(".")
    if key in ANSWER_WORDS:
        return ANSWER_WORDS[key]
    if section == "identity" and name.endswith("_level"):
        return f"your {name.removesuffix('_level').capitalize()} level"
    if section == "licences_and_certifications":
        return f"whether you hold {name} (yes or no)"
    return name.replace("_", " ")


def _to_give(key: str) -> str:
    """What to do about an unresolved knockout: the answer to give, in plain words, and where to give it."""
    section, _, name = key.partition(".")
    where = f'{ANSWERS_FILE}, under "{section}"' + (f', "{name}"' if name else "")
    return f"answer {answer_words(key)} in your Application answers ({where}) to resolve it"


def _item(kind: str, quote: str, status: str, detail: str, answer_key: str | None = None, answer=None) -> dict:
    return {"kind": kind, "quote": quote, "status": status, "answer_key": answer_key, "answer": _shown(answer),
            "detail": detail}


def _from_answer(kind: str, quote: str, answers: dict, key: str, meets: bool, needs: str) -> dict:
    """A knockout resolved by one yes/no Application answer; `meets` is the answer that meets it, `needs` says what
    the posting asks in plain words."""
    value = _answer(answers, key)
    said = _yes_no(value)
    if said is None:
        why = "you haven't answered it yet" if value is None else "your answer doesn't say yes or no"
        return _item(kind, quote, "unknown", f"The posting {needs}; {why}: {_to_give(key)}.", key, value)
    if said == meets:
        return _item(kind, quote, "pass", f"The posting {needs}; your answer meets it.", key, value)
    return _item(kind, quote, "fail", f"The posting {needs}; your answer doesn't meet it: {IF_SET}.", key, value)


SPONSOR = re.compile(r"\bsponsor\w*")
NEGATION = re.compile(r"\b(?:no|not|unable|cannot|can.?t|won.?t|don.?t|without)\b")
ABROAD = re.compile(r"(?<![\w.])(?:united states|usa|u\.s\.?|uk|united kingdom|eu|european union|europe|canada)"
                    r"(?![\w])")


def _authorization(sentence: str, answers: dict) -> dict:
    """A work-authorization requirement (or a posting that won't sponsor a visa), resolved from the work-eligibility
    answers: for Brazil, unless the posting names the US, the UK, the EU or Canada."""
    f = fold(sentence)
    if ABROAD.search(f):
        return _from_answer("work_authorization", sentence, answers,
                            "work_eligibility.requires_sponsorship_us_uk_eu", False,
                            "asks for authorization to work in the US, the UK, the EU or Canada without a visa")
    if AUTHORIZATION.search(f):
        return _from_answer("work_authorization", sentence, answers, "work_eligibility.authorized_to_work_in_brazil",
                            True, "asks for authorization to work where you live")
    return _from_answer("work_authorization", sentence, answers, "work_eligibility.requires_sponsorship_for_brazil",
                        False, "won't sponsor a visa")


ON_SITE = re.compile(r"\b(?:on[- ]?site|in[- ]office|in the office|office[- ]based|relocat\w*|"
                     r"hybrid (?:role|position|work\w*|schedule|setup|arrangement)|(?:is|be) hybrid)\b")
NOT_REQUIRED = re.compile(r"\b(?:no|not|never|without|optional)\b")


def _on_site(sentence: str, answers: dict) -> dict:
    """On-site work or relocation, resolved from the relocation answer (met at once when it's in the Candidate's
    own city)."""
    city = _answer(answers, "identity.city")
    if city and re.search(rf"\b{re.escape(fold(str(city)))}\b", fold(sentence)):
        return _item("on_site_or_relocation", sentence, "pass", "The posting's office is in your city.",
                     "identity.city", city)
    return _from_answer("on_site_or_relocation", sentence, answers, "work_eligibility.willing_to_relocate", True,
                        "asks for on-site work or relocation")


LICENCE = re.compile(r"\b(?:certification|certificate|certified|accreditation|"
                     r"licen[cs]e[ds]?(?! (?:management|agreements?|compliance|keys?|models?|servers?|fees?)\b))\b",
                     re.I)
ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,6}\b")
NAMED = re.compile(r"((?:[A-Z][\w+&-]*\s+){1,4})(?:certification|certificate|licen[cs]e)", re.I)


def _licence_name(sentence: str) -> str | None:
    """The licence or certification a sentence names: the acronym nearest its licence word ("PMP"), else the words
    before it, else None."""
    at = LICENCE.search(sentence).start()
    acronyms = sorted(ACRONYM.finditer(sentence), key=lambda m: abs(m.start() - at))
    named = NAMED.search(sentence)
    return acronyms[0].group(0) if acronyms else named.group(1).strip() if named else None


def _licence(sentence: str, answers: dict) -> dict:
    """A required licence or certification, resolved only from the Application answers' licences and
    certifications (a Fact bank entry doesn't count: the form question is what can reject)."""
    given = answers.get("licences_and_certifications") or {}
    given = given if isinstance(given, dict) else {}
    f = fold(sentence)
    name = next((n for n in given if re.search(rf"\b{re.escape(fold(str(n)))}\b", f)), None) or _licence_name(sentence)
    key =f"licences_and_certifications.{name}" if name else "licences_and_certifications"
    value = given.get(name) if name else None
    said = _yes_no(value)
    needs = f"requires {name or 'a licence or certification'}"
    if said is None:
        return _item("licence_or_certification", sentence, "unknown",
                     f"The posting {needs}; {_to_give(key)}.", key, value)
    if said:
        return _item("licence_or_certification", sentence, "pass", f"The posting {needs}; your answer meets it.",
                     key, value)
    return _item("licence_or_certification", sentence, "fail", f"The posting {needs}; your answer doesn't meet it: "
                                                               f"{IF_SET}.", key, value)


LANGUAGES = {"english": ("english", "ingles"), "portuguese": ("portuguese", "portugues"),
             "spanish": ("spanish", "espanol", "espanhol"), "german": ("german", "alemao", "aleman"),
             "french": ("french",), "italian": ("italian", "italiano"), "dutch": ("dutch",),
             "japanese": ("japanese",), "mandarin": ("mandarin", "chinese"), "korean": ("korean",),
             "hebrew": ("hebrew",), "arabic": ("arabic",), "russian": ("russian",)}
LEVELS = [  # a language level in the posting's or the Candidate's words -> its rank
    (r"\b(?:native|mother tongue|bilingual|c2)\b", 5), (r"\b(?:fluen\w*|excellent|full professional|c1)\b", 4),
    (r"\b(?:advanced|proficien\w*|professional|business|working|strong|good|b2)\b", 3),
    (r"\b(?:intermediate|conversational|b1)\b", 2), (r"\b(?:basic|beginner|elementary|a[12])\b", 1)]
ANY_LEVEL = 2  # a posting that requires a language without saying how well
REQUIRED = re.compile(r"\b(?:required|requirement|must|mandatory|essential|needed|need)\b")
PLUS = re.compile(r"\b(?:plus|bonus|nice[- ]to[- ]have|preferred|preferably|desirable|advantage|diferencial)\b")


def _rank(text: str) -> int | None:
    f = fold(text)
    return next((rank for pattern, rank in LEVELS if re.search(pattern, f)), None)


def _languages(clause: str) -> list[list[str]]:
    """The languages a clause names, in order, grouped where it offers alternatives ("Portuguese or Spanish")."""
    f = fold(clause)
    found = sorted((m.start(), m.end(), lang) for lang, words in LANGUAGES.items() for w in words
                   for m in [re.search(rf"\b{w}\b", f)] if m)
    groups: list[list[str]] = []
    for i, (start, _, lang) in enumerate(found):
        if groups and lang in groups[-1]:
            continue
        if groups and re.search(r"\bor\b|/", f[found[i - 1][1]:start]):
            groups[-1].append(lang)
        else:
            groups.append([lang])
    return groups


def _one_language(clause: str, lang: str, answers: dict) -> dict:
    key = f"identity.{lang}_level"
    value = _answer(answers, key)
    needed = _rank(clause) or ANY_LEVEL
    needs = f"requires {lang.capitalize()}"
    if value is None:
        return _item("language", clause, "unknown", f"The posting {needs}; you haven't answered it yet: "
                                                    f"{_to_give(key)}.", key, value)
    have = _rank(str(value))
    if have is None:
        return _item("language", clause, "unknown", f"The posting {needs}; your answer doesn't say a level "
                                                    f"(basic, intermediate, advanced, fluent or native).", key, value)
    if have >= needed:
        return _item("language", clause, "pass", f"The posting {needs}; your level meets it.", key, value)
    return _item("language", clause, "fail", f"The posting {needs} at a higher level than yours: {IF_SET}.", key,
                 value)


def _language(clause: str, alternatives: list[str], answers: dict) -> dict:
    """A required language, or one of several alternatives, resolved from the language-level answers."""
    tried = [_one_language(clause, lang, answers) for lang in alternatives]
    for status in ("pass", "unknown", "fail"):
        for item in tried:
            if item["status"] == status:
                return item


UTC_OFFSET = re.compile(r"\b(?:utc|gmt)\s?([+\-−–])\s?(\d{1,2})\b")
ZONES = {"pacific": -8, "pst": -8, "pdt": -7, "pt": -8, "mountain": -7, "mst": -7, "mt": -7, "central time": -6,
         "cst": -6, "ct": -6, "eastern": -5, "est": -5, "edt": -4, "et": -5, "cet": 1, "cest": 2, "bst": 1,
         "central european": 1, "brt": -3, "brasilia time": -3, "gmt": 0}
ZONE = re.compile(r"\b(" + "|".join(sorted(map(re.escape, ZONES), key=len, reverse=True)) + r")\b")
ZONE_CONTEXT = re.compile(r"\b(?:hours?|overlap\w*|time ?zones?|timezones?|working|available|availability)\b")


def _offsets(text: str, context: bool = True) -> list[int]:
    """The UTC offsets a text names, as numbers or as zone names; in a posting a zone name counts only next to
    words about working hours or time zones (`context`)."""
    f = fold(text)
    found = [int(n) * (1 if sign == "+" else -1) for sign, n in UTC_OFFSET.findall(f)]
    if not found and (not context or ZONE_CONTEXT.search(f)):
        found = [ZONES[z] for z in ZONE.findall(UTC_OFFSET.sub(" ", f))]
    return found


def _timezone(sentence: str, offsets: list[int], answers: dict) -> dict:
    """A time-zone requirement: met when the Candidate's own time zone is in the posting's range, otherwise only
    their answer about overlapping working hours can resolve it."""
    key, value = "identity.timezone", _answer(answers, "identity.timezone")
    mine = _offsets(str(value), context=False) if value else []
    if not mine:
        return _item("timezone", sentence, "unknown", f"The posting asks for a time zone; "
                                                      f"{_to_give(key)}.", key, value)
    if min(offsets) <= mine[0] <= max(offsets):
        return _item("timezone", sentence, "pass", "The posting's time zones include yours.", key, value)
    key = "availability.hours_overlap"
    value = _answer(answers, key)
    if value is None or (isinstance(value, str) and not value.strip()):
        return _item("timezone", sentence, "unknown", f"The posting asks for working hours outside your time zone; "
                                                      f"{_to_give(key)}.", key, None)
    if _yes_no(value) is False:
        return _item("timezone", sentence, "fail", f"The posting asks for working hours your answer rules out: "
                                                   f"{IF_SET}.", key, value)
    return _item("timezone", sentence, "pass", "The posting asks for working hours outside your time zone; your "
                                               "answer about overlapping hours meets it.", key, value)


UNITS = r"(?:years?|yrs|anos)"  # how a posting or an answer writes years
YEARS = re.compile(rf"\d{{1,2}}\s*\+?\s*(?:-\s*\d{{1,2}}\s*)?{UNITS}\b")


ANSWERED_YEARS = re.compile(rf"(\d{{1,2}})\s*\+?(?:\s*{UNITS})?")


def answered_years(value) -> int | None:
    """A whole number of years as answered (8, "8", "8 years", "8+ years": at least 8), or None when the answer doesn't
    say exactly one ("since 2019", "5-7 years", 4.9, -1). The Knockout check, a form asking the years and an answer
    to that question read it with this, so they never disagree, and a form never states a number the Candidate
    didn't."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    found = ANSWERED_YEARS.fullmatch(fold(value).strip()) if isinstance(value, str) else None
    return int(found.group(1)) if found else None


def _minimum_years(posting: str, required: int, answers: dict) -> dict:
    """The minimum years the posting asks for, resolved only from the years of product experience in the
    Application answers (what a form asking it gets)."""
    quote = next((s for s in sentences(posting) if YEARS.search(fold(s)) and required_years(s) == required),
                 f"{required}+ years")
    value = _answer(answers, YEARS_KEY)
    years = answered_years(value)
    needs = f"asks for {required}+ years"
    if years is None:
        why = "you haven't answered it yet" if value is None else "your answer doesn't say a number of years"
        return _item("minimum_years", quote, "unknown", f"The posting {needs}; {why}: {_to_give(YEARS_KEY)}.",
                     YEARS_KEY, value)
    if years >= required:
        return _item("minimum_years", quote, "pass", f"The posting {needs}; your answer meets it.", YEARS_KEY, value)
    return _item("minimum_years", quote, "fail", f"The posting {needs}, more than your answer: {IF_SET}.", YEARS_KEY,
                 value)


def _location(el) -> dict:
    """Where the Candidate lives, resolved from the Job's Eligibility (a location question is a common knockout)."""
    evidence = "; ".join(el.evidence)  # the posting's or the location field's words, when there are any
    if el.status == "ELIGIBLE":
        return _item("location", evidence, "pass", "The posting hires where you live.")
    if el.status == "INELIGIBLE":
        return _item("location", evidence, "fail", f"The posting doesn't hire where you live: {IF_SET}.")
    return _item("location", evidence, "unknown", "The posting doesn't say clearly that it hires where you live: "
                                                  "verify it before applying.")


@dataclass(frozen=True)
class FileLimits:
    """The CV files an applicant tracking system reads: accepted formats (file extensions) and the largest size."""
    formats: tuple[str, ...] = ("pdf", "docx")
    max_mb: float = 2.5
    source: str = "general rules"  # where the limits come from, shown to the Candidate

    def to_dict(self) -> dict:
        """The limits as stored with the readability check: formats, max_mb and source."""
        return {"formats": list(self.formats), "max_mb": self.max_mb, "source": self.source}


GENERAL_LIMITS = FileLimits()  # the research note's general rule: .docx or .pdf under 2.5 MB


READABILITY_LABELS = {
    "readable": "The file opens", "text_extractable": "Selectable text", "standard_headings": "Standard headings",
    "contact_details": "Contact details in the body", "dates_parseable": "Dates a parser can read",
    "titles_and_companies": "Job titles and companies as text", "no_images": "No images",
    "no_tables_or_text_boxes": "No tables or text boxes", "single_column": "One column",
    "headers_footers": "Nothing in headers or footers", "plain_glyphs": "No icon glyphs", "length": "Length",
    "file_format": "Accepted format", "file_size": "File size"}
RISK = {"fail": "high", "warn": "some"}


def readability_label(name: str) -> str:
    """A CV parsing or file check in plain words."""
    return READABILITY_LABELS.get(name, name.replace("_", " ").capitalize())


def readability(cv_path: Path, parsing: list, limits: FileLimits = GENERAL_LIMITS) -> dict:
    """CV readability: the CV parsing checks (`cv.ats.parsing_checks`) plus the system's file limits. A failure is a
    risk of the CV not being scored, never of rejection: a system that can't read a CV leaves it unscored."""
    if not cv_path.exists():
        return {"status": "unchecked", "summary": f"not checked: no CV file at {cv_path.name}", "file": cv_path.name,
                "limits": limits.to_dict(), "items": []}
    fmt = cv_path.suffix.lower().lstrip(".")
    accepted = ", ".join(f.upper() for f in limits.formats)
    size = cv_path.stat().st_size / (1024 * 1024)
    items = [{"name": c.name, "status": c.status, "detail": c.detail} for c in parsing if c.name != "file_format"]
    items += [{"name": "file_format", "status": "pass" if fmt in limits.formats else "fail",
               "detail": f"{fmt.upper() or 'no extension'} (accepted: {accepted})"},
              {"name": "file_size", "status": "pass" if size <= limits.max_mb else "fail",
               "detail": f"{size:.1f} MB (limit: {limits.max_mb:g} MB)"}]
    for item in items:
        item["label"] = readability_label(item["name"])
    worst = next((s for s in ("fail", "warn") if any(i["status"] == s for i in items)), None)
    status = RISK.get(worst, "low")
    flagged = [i["label"] for i in items if i["status"] == worst]
    summary = f"{status} risk of not being scored" + (f": {', '.join(flagged)}" if flagged else "")
    return {"status": status, "summary": summary, "file": cv_path.name, "limits": limits.to_dict(), "items": items}


LEVEL_RANK = {"associate": 0, "mid": 1, "senior": 2, "lead": 3, "staff": 3, "head": 4}
LEVEL_WORDS = {"associate": "associate level", "mid": "mid level", "senior": "senior level", "lead": "lead level",
               "staff": "staff or principal level", "head": "head or director level"}
NOT_THE_ROLE = re.compile(r"\b(?:senior|sr|staff|principal|group|lead|head of|head|associate|junior|jr|entry[- ]level|"
                          r"director of|director|iii|ii)\b\.?")


def _role(title: str) -> str:
    """A title's role without its level or qualifier: "Senior Product Manager, AI Platform" -> "product manager"."""
    core = re.split(r",|\s[-–|]\s|\(|:", fold(title))[0]
    return " ".join(NOT_THE_ROLE.sub(" ", core).split())


def title_seniority(posting_title: str, required: int | None, roles: list[dict], years: int | None) -> dict:
    """Title & seniority: the posting's title level and years against the Fact bank's most recent title, exactly as
    written, and its years in product. Aligned: the same level, or one below; stretch: one level above, or up to
    two years short; mismatch: further apart than that."""
    latest = max(roles, key=lambda r: str(r.get("start") or ""), default={})
    yours = str(latest.get("title") or "")
    posting_level, your_level = role_filter.title_seniority(posting_title), role_filter.title_seniority(yours)
    gap = LEVEL_RANK[posting_level] - LEVEL_RANK[your_level]
    short = max(0, required - years) if required and years is not None else 0
    status = "mismatch" if abs(gap) >= 2 or short > 2 else "stretch" if gap == 1 or short else "aligned"
    apart = {0: "like", 1: "one level above", -1: "one level below"}.get(gap, "two or more levels above" if gap > 0
                                                                          else "two or more levels below")
    detail = [f'The posting is {LEVEL_WORDS[posting_level]} ("{posting_title}"), {apart} your most recent title '
              f'"{yours}".' if yours else "Your Fact bank has no job title to compare with."]
    if required:
        detail.append(f"It asks for {required}+ years; you have {years} in product." if years is not None
                      else f"It asks for {required}+ years; your Fact bank has no start date for your product "
                           f"experience.")
    role = _role(posting_title)
    held = {_role(str(r.get("title") or "")) for r in roles}
    if role and not any(h and (h in role or role in h) for h in held):
        detail.append(f'None of your CV titles names this role ("{posting_title}").')
    return {"status": status, "posting_title": posting_title, "posting_level": posting_level, "your_title": yours,
            "your_level": your_level, "years_required": required, "years": years, "detail": " ".join(detail)}


def knockout(posting: str, answers: dict, el) -> dict:
    """The Knockout check: each knockout requirement the posting states, resolved only from the Application answers
    and the Job's Eligibility `el`; failed when one fails, unknown when one can't be resolved."""
    items = [_location(el)]
    for s in sentences(posting):
        f = fold(s)
        if AUTHORIZATION.search(f) or (SPONSOR.search(f) and NEGATION.search(f)):
            items.append(_authorization(s, answers))
        if ON_SITE.search(f) and not NOT_REQUIRED.search(f):
            items.append(_on_site(s, answers))
        if LICENCE.search(f) and REQUIRED.search(f) and not PLUS.search(f):
            items.append(_licence(s, answers))
        offsets = _offsets(s)
        if offsets:
            items.append(_timezone(s, offsets, answers))
        for clause in (c.strip() for c in s.split(";")):
            f = fold(clause)
            if PLUS.search(f) or not (REQUIRED.search(f) or _rank(clause)):
                continue
            items += [_language(clause, group, answers) for group in _languages(clause)]
    required = required_years(posting)
    if required:
        items.append(_minimum_years(posting, required, answers))
    failed = [i for i in items if i["status"] == "fail"]
    unknown = [i for i in items if i["status"] == "unknown"]
    if failed:
        status, summary = "fail", f"{len(failed)} knockout requirement(s) your answers don't meet: {IF_SET}"
    elif unknown:
        status, summary = "unknown", f"{len(unknown)} knockout requirement(s) to resolve"
    else:
        status, summary = "pass", "your Application answers and Eligibility meet every knockout requirement found"
    return {"status": status, "summary": summary, "items": items}


KNOCKOUT_LABELS = {"location": "Where you live", "work_authorization": "Work authorization", "timezone": "Time zone",
         "language": "Language", "on_site_or_relocation": "On-site or relocation",
         "licence_or_certification": "Licence or certification", "minimum_years": "Minimum years"}
MARKS = {"pass": "+", "fail": "-", "unknown": "?", "warn": "~"}
KNOCKOUT_WORDS = {"pass": "passed", "fail": "failed", "unknown": "not resolved yet"}  # the Knockout check's status
TITLE_WORDS = {"aligned": "in line with your level", "stretch": "a stretch", "mismatch": "a mismatch"}  # title & seniority


def _knockout_line(item: dict) -> str:
    if item["kind"] == "location":
        quote = f"Eligibility: {item['quote']}. " if item["quote"] else ""
    else:
        quote = f'"{item["quote"]}" '
    answer = f" Your answer: {item['answer']}." if item["answer_key"] and item["answer"] is not None else ""
    return f"      {MARKS[item['status']]} {KNOCKOUT_LABELS[item['kind']]} — {quote}{item['detail']}{answer}"


def limits_text(limits: dict) -> str:
    """Stored file limits in plain words: "general rules: PDF or DOCX up to 2.5 MB", "Greenhouse: DOC, DOCX, PDF, RTF
    or TXT up to 2.5 MB"."""
    formats = [f.upper() for f in limits["formats"]]
    named = f"{', '.join(formats[:-1])} or {formats[-1]}" if len(formats) > 1 else "".join(formats)
    return f"{limits['source']}: {named} up to {limits['max_mb']:g} MB"


def render_checks(checks: dict | None) -> list[str]:
    """The separate checks as plain-word lines, under the ATS match in `gmj show`."""
    if not checks:
        return []
    knockout, title, readability = checks["knockout"], checks["title"], checks["readability"]
    lines = ["  Separate checks (never averaged into the percent):",
             f"    Knockout check: {KNOCKOUT_WORDS[knockout['status']]} — {knockout['summary']}",
             *(_knockout_line(i) for i in knockout["items"]),
             f"    Title & seniority: {TITLE_WORDS[title['status']]} — {title['detail']}"]
    if readability["status"] == "unchecked":
        return lines + [f"    CV readability: {readability['summary']}"]
    lines.append(f"    CV readability: {readability['summary']} ({readability['file']}; "
                 f"{limits_text(readability['limits'])})")
    flagged = [i for i in readability["items"] if i["status"] != "pass"]
    lines += [f"      {MARKS[i['status']]} {i['label']}: {i['detail']}" for i in flagged]
    passed = len(readability["items"]) - len(flagged)
    if not flagged:
        lines.append(f"      + all {passed} checks passed")
    elif passed:
        lines.append(f"      + {passed} other check{'s' if passed > 1 else ''} passed")
    return lines


def summary_line(checks: dict) -> str:
    """The three checks on one line, for the daily report: each status, and what to do about a knockout."""
    knockout = checks["knockout"]
    ko = f"knockout check {KNOCKOUT_WORDS[knockout['status']]}"
    if knockout["status"] == "fail":
        failed = dict.fromkeys(KNOCKOUT_LABELS[i["kind"]] for i in knockout["items"] if i["status"] == "fail")
        ko += f": {IF_SET} ({', '.join(failed)})"
    elif knockout["status"] == "unknown":
        unknown = [i for i in knockout["items"] if i["status"] == "unknown"]
        todo = [f"answer {answer_words(i['answer_key'])}" for i in unknown if i["answer_key"]]
        todo += ["verify where the employer hires"] * any(i["kind"] == "location" for i in unknown)
        ko += f" ({'; '.join(dict.fromkeys(todo)) or 'see gmj show'})"
    return (f"{ko} · title & seniority {TITLE_WORDS[checks['title']['status']]} · CV readability: "
            f"{checks['readability']['summary']}")
