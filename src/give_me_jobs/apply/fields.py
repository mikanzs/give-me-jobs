"""Decide what to put in each application-form field — or refuse.
Unknown or sensitive answers BLOCK the application and are queued for the candidate (never guessed)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from .. import records
from ..checks import answered_years
from ..textutil import fold

FILL, SELECT, CHECK, UPLOAD, SKIP, BLOCK = "fill", "select", "check", "upload", "skip", "block"
DECLINE = re.compile(r"decline|prefer not|don.?t wish|do not wish|not to (say|answer|disclose)|rather not|i don.?t want", re.I)


@dataclass
class Field:
    idx: str
    tag: str
    type: str
    label: str
    required: bool
    options: list[str] = field(default_factory=list)
    name: str = ""


@dataclass
class Resolution:
    action: str
    value: str | None = None
    reason: str = ""
    sensitive: bool = False


@dataclass
class Context:
    answers: dict
    contact: dict
    cv_path: str
    cover_path: str | None
    source: str
    approved: dict           # folded label -> answer (from answers.yaml approved_answers + this job's answered questions)
    free_text: Callable[[str], str | None] | None = None   # LLM drafter (fact-guarded) or None


def _a(ctx: Context, dotted: str):
    node = ctx.answers
    for p in dotted.split("."):
        node = (node or {}).get(p) if isinstance(node, dict) else None
    return node


def _yn(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return "Yes" if v else "No"
    return str(v)


def pick_option(options: list[str], value: str) -> str | None:
    v = fold(value)
    opts = [(o, fold(o)) for o in options if o and not re.fullmatch(r"(select|choose|--).*", fold(o))]
    for o, fo in opts:
        if fo == v:
            return o
    for o, fo in opts:
        if v and (fo.startswith(v) or v in fo.split()):
            return o
    for o, fo in opts:
        if v and v in fo:
            return o
    return None


def _out(f: Field, value: str | None, reason: str, sensitive: bool = False) -> Resolution:
    if value is None or value == "":
        if f.required:
            return Resolution(BLOCK, None, records.NOT_ANSWERED.write(what=reason), sensitive)
        return Resolution(SKIP, None, "optional and unknown")
    if f.tag == "select" or f.type == "radio":
        opt = pick_option(f.options, value)
        if opt is None:
            return Resolution(BLOCK if f.required else SKIP, None, records.NO_OPTION.write(value=value), sensitive)
        return Resolution(SELECT, opt, reason, sensitive)
    if f.type == "checkbox":
        return Resolution(CHECK if fold(value) in ("yes", "true") else SKIP, None, reason, sensitive)
    return Resolution(FILL, value, reason, sensitive)


TRAVEL = re.compile(r"\btravel(l?ing)?\b")
WILLING = re.compile(r"\b(willing|able|open|comfortable|available|happy|ok|okay)\b")
TRAVEL_NEEDED = re.compile(r"\btravel(l?ing)? (is )?(required|requirement|up to)\b")
CURRENCIES = {"BRL": r"brl|r\$|reais|real", "USD": r"usd|us\$|dollars?", "EUR": r"eur|euros?|€", "GBP": r"gbp|pounds?|£",
              "CAD": r"cad|canadian dollars?"}  # how a form names the currency it asks in
NOT_A_YEAR = re.compile(r"\b(month|monthly|mensal|hour|hourly|day|daily|week|weekly)\b")
A_YEAR = re.compile(r"\b(years?|yearly|annual|annually|per annum|anual|anuais|ao ano|por ano|al ano|a year|p\.a\.?)(?!\w)")
LOWEST = re.compile(r"\b(minimum|min|lowest|minima|minimo)\b")
HIGHEST = re.compile(r"\b(maximum|max|highest|maxima|maximo)\b")


def _whole(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return int(value.strip()) if isinstance(value, str) and value.strip().isdigit() else None


def _amount(f: Field, L: str, ctx: Context) -> str | None:
    """A salary question that asks for a number or a range, answered from the minimum and target expected
    compensation (whole amounts per year, in the answered currency) only when the question names that currency and a
    yearly period. "" when they can't answer it (unknown, no currency or another one named, no period or another one
    named, or a maximum, which the target never answers), so the form waits for the Candidate. None: the question asks
    in words."""
    ranged = re.search(r"\brange\b", L)
    low = LOWEST.search(L)
    if not (f.type == "number" or ranged or low or HIGHEST.search(L) or re.search(r"\b(target|ideal)\b", L)):
        return None
    currency = _a(ctx, "compensation.currency")
    code = currency.strip().upper() if isinstance(currency, str) else ""
    names = {**CURRENCIES, **({code: re.escape(code.lower())} if code and code not in CURRENCIES else {})}
    named = [name for name, words in names.items() if re.search(rf"(?<!\w)({words})(?!\w)", L)]
    if not code or named != [code] or not A_YEAR.search(L) or NOT_A_YEAR.search(L) or HIGHEST.search(L):
        return ""
    lowest, target = _whole(_a(ctx, "compensation.expected_min")), _whole(_a(ctx, "compensation.expected_target"))
    if ranged:
        if f.type == "number" or lowest is None or target is None:
            return ""
        return f"{code} {lowest:,} to {target:,} per year"
    amount = lowest if low else target
    if amount is None:
        return ""
    return str(amount) if f.type == "number" else f"{code} {amount:,} per year"


def asks_years_in_product(question: str) -> bool:
    """Whether a form question asks the Candidate's years of product experience (not years with a specific skill):
    one answer for every form, their Application answer, which the minimum-years Knockout check reads too."""
    q = fold(question)
    return bool(re.search(r"\byears\b", q) and re.search(r"\b(experience|how many)\b", q)
                and re.search(r"\b(product|pm|relevant|professional|total)\b", q))


def resolve(f: Field, ctx: Context) -> Resolution:
    L = fold(f.label)
    c = ctx.contact

    # previously approved answers win (exact question text)
    if L in ctx.approved:
        return _out(f, ctx.approved[L], "approved answer")

    # ---- sensitive categories -------------------------------------------------
    if re.search(r"\bpronouns?\b", L):  # the Candidate's own words, given or not: never sensitive (board-design 07)
        if _a(ctx, "identity.pronouns"):
            return _out(f, _a(ctx, "identity.pronouns"), "pronouns")
        declined = next((o for o in f.options if DECLINE.search(o)), None) if f.required else None
        return Resolution(SELECT, declined, "pronouns: declined") if declined else _out(f, None, "pronouns")
    if re.search(r"\b(gender|race|racial|ethnic|veteran|disabilit|hispanic|latin[oax]\b|sexual orientation|transgender|lgbt|date of birth|birth ?date|age range)\b", L):
        if f.required:
            opt = next((o for o in f.options if DECLINE.search(o)), None)
            if opt:
                return Resolution(SELECT, opt, "demographic: declined", True)
            return Resolution(BLOCK, None, records.DEMOGRAPHIC, True)
        return Resolution(SKIP, None, "optional demographic: never auto-filled", True)
    if re.search(r"\b(criminal|convict|felony|background check|arrest|offen[cs]e)\b", L):
        return Resolution(BLOCK, None, records.CRIMINAL, True)
    if re.search(r"\b(sponsor|sponsorship|visa)\b", L):
        if re.search(r"\bbrazil|brasil\b", L):
            return _out(f, _yn(_a(ctx, "work_eligibility.requires_sponsorship_for_brazil")), "sponsorship (Brazil)", True)
        return _out(f, _yn(_a(ctx, "work_eligibility.requires_sponsorship_us_uk_eu")), "visa sponsorship", True)
    if re.search(r"\b(authori[sz]ed|eligible|legally|right) to work\b|\bwork (authori[sz]ation|permit|eligibility)\b", L):
        if re.search(r"\bbrazil|brasil|country (where|in which) you (live|reside)|current country|country of residence\b", L):
            return _out(f, _yn(_a(ctx, "work_eligibility.authorized_to_work_in_brazil")), "work authorization (Brazil)", True)
        return Resolution(BLOCK, None, records.OTHER_COUNTRY.write(country="Brazil"), True)
    if re.search(r"\b(citizenship|nationality|citizen of)\b", L):
        return _out(f, _a(ctx, "work_eligibility.nationality"), "nationality", True)
    if re.search(r"\brelocat", L):
        return _out(f, _yn(_a(ctx, "work_eligibility.willing_to_relocate")), "relocation", True)
    if re.search(r"\bcnpj\b", L) and re.search(r"\b(have|hold|own)\b", L):
        return _out(f, _yn(_a(ctx, "work_eligibility.has_cnpj")), "CNPJ", True)
    if re.search(r"\b(employer of record|eor)\b", L):
        return _out(f, _yn(_a(ctx, "work_eligibility.open_to_eor")), "employer of record", True)
    if TRAVEL.search(L) and (WILLING.search(L) or TRAVEL_NEEDED.search(L)):
        return _out(f, _yn(_a(ctx, "work_eligibility.willing_to_travel")), "travel", True)
    if re.search(r"\b(contractor|independent contractor|\bpj\b|cnpj)\b", L):
        return _out(f, _yn(_a(ctx, "work_eligibility.open_to_contractor_pj")), "contract type", True)
    if re.search(r"\b(which|what|preferred|salary|compensation|pay) currency\b|\bcurrency (of|for) (your )?"
                 r"(salary|compensation|pay)\b", L) or L.strip(" *:?") == "currency":
        return _out(f, _a(ctx, "compensation.currency"), "salary currency", True)
    if re.search(r"\b(salary|compensation|pay expectation|desired pay|expected pay|rate expectation|pretens[aã]o|remunera)\b", L):
        amount = _amount(f, L, ctx)
        if amount is not None:  # asked for a number or a range: the minimum and target, never anything else
            return _out(f, amount, "salary expectation (minimum and target)", True)
        v =_a(ctx, "compensation.brl_expected_text") if re.search(r"\b(brl|r\$|reais)\b", L) else _a(ctx, "compensation.expected_text")
        return _out(f, v, "salary expectation", True)
    if re.search(r"\b(privacy|consent|data processing|gdpr|lgpd|terms|i agree|acknowledge|certify|attest)\b", L):
        if re.search(r"\b(marketing|newsletter|promotional|job alerts?|talent community|future (roles|opportunities|openings))\b", L):
            return Resolution(SKIP, None, "marketing/talent-pool opt-in: never ticked")
        if re.search(r"\b(certify|attest)\b", L):
            return Resolution(BLOCK, None, records.LEGAL_ATTESTATION, True)
        ok = _a(ctx, "consents.accept_privacy_policy_to_apply")
        if f.required:
            return Resolution(CHECK, None, records.PRIVACY_CONSENT) if ok else Resolution(
                BLOCK, None, f"{records.PRIVACY_CONSENT} (enable consents.accept_privacy_policy_to_apply)", True)
        return Resolution(SKIP, None, "optional consent")
    if re.search(r"\b(marketing|newsletter|subscribe|job alerts?|talent community|sms updates|text messages)\b", L):
        return Resolution(SKIP, None, "marketing opt-in: never ticked")

    # ---- documents ----------------------------------------------------------------
    if f.type == "file":
        if re.search(r"cover", L):
            return Resolution(UPLOAD, ctx.cover_path, "cover letter") if ctx.cover_path else (
                Resolution(BLOCK, None, f"{records.COVER_LETTER_REQUIRED} but none generated") if f.required
                else Resolution(SKIP, None, "no cover letter"))
        if re.search(r"resume|cv|curr[ií]culo", L) or not L:
            return Resolution(UPLOAD, ctx.cv_path, "CV")
        return Resolution(BLOCK if f.required else SKIP, None, records.UNKNOWN_UPLOAD.write(label=f.label))
    if re.search(r"\bcover letter\b", L) and f.tag == "textarea":
        if ctx.cover_path and ctx.free_text:
            return Resolution(FILL, ctx.free_text("__cover_letter_text__"), "cover letter text")
        return _out(f, None, "cover letter text")

    # ---- identity / contact -------------------------------------------------------
    if re.search(r"\bpreferred (first )?name\b", L):
        return _out(f, _a(ctx, "identity.preferred_name"), "preferred name")
    if re.search(r"\b(full name|your name|nome completo|legal name)\b", L) or L.strip(" *:") in ("name", "nome"):
        return _out(f, c.get("full_name"), "full name")
    if re.search(r"\b(first name|given name|primeiro nome)\b", L):
        return _out(f, c.get("first_name"), "first name")
    if re.search(r"\b(last name|surname|family name|sobrenome)\b", L):
        return _out(f, c.get("last_name"), "last name")
    if re.search(r"\b(street|home|mailing|postal) address\b|\bzip\b|\bpostal code\b|\bcep\b", L):
        return _out(f, None, "postal address")
    if "email" in L or "e-mail" in L:
        return _out(f, c.get("email"), "email")
    if re.search(r"\b(phone|mobile|telephone|celular|telefone|whatsapp)\b", L):
        return _out(f, c.get("phone"), "phone")
    linkedin = _a(ctx, "identity.linkedin_url") or c.get("linkedin")  # the answer, else the one on the CV
    if "linkedin" in L:
        return _out(f, linkedin, "LinkedIn")
    if "github" in L:
        return _out(f, _a(ctx, "identity.github_url"), "GitHub")
    if re.search(r"\b(website|portfolio|personal site|other links?)\b", L):
        return _out(f, _a(ctx, "identity.portfolio_url") or (linkedin if f.required else None), "website")
    if re.search(r"\bcountry\b", L) and not re.search(r"\b(authori|work)\b", L):
        return _out(f, _a(ctx, "identity.country"), "country")
    if re.search(r"\bcity\b", L):
        return _out(f, _a(ctx, "identity.city"), "city")
    if re.search(r"\b(state|province)\b", L):
        return _out(f, _a(ctx, "identity.state"), "state")
    if re.search(r"\b(location|where are you (based|located)|current location|address|localiza)\b", L):
        city = _a(ctx, "identity.city")
        return _out(f, f"{city}, {_a(ctx, 'identity.state')}, Brazil" if city else "Brazil", "location")
    if re.search(r"\btime ?zone\b", L):
        return _out(f, _a(ctx, "identity.timezone"), "timezone")
    if re.search(r"\b(current|most recent) (company|employer)\b|\bcompany name\b|\borganization\b", L):
        return _out(f, _a(ctx, "identity.current_company"), "current company")
    if re.search(r"\b(current|most recent) (job )?(title|role|position)\b", L):
        return _out(f, _a(ctx, "identity.current_title"), "current title")
    if asks_years_in_product(f.label):
        years = answered_years(_a(ctx, "identity.years_pm_experience"))  # as the Knockout check reads it
        if years is None:  # named as the Preferences page names the answer to give
            return _out(f, None, "years of experience in product")
        return _out(f, str(years), "years of experience in product, from your Application answers")
    if re.search(r"\byears\b", L) and re.search(r"\b(experience|how many)\b", L):
        return _out(f, None, "years of experience with a specific skill")
    if re.search(r"\benglish\b", L):
        return _out(f, _a(ctx, "identity.english_level"), "English level")
    if re.search(r"\bportuguese|portugues\b", L):
        return _out(f, _a(ctx, "identity.portuguese_level"), "Portuguese level")
    if re.search(r"\bspanish|espanol\b", L):
        return _out(f, _a(ctx, "identity.spanish_level"), "Spanish level")
    if re.search(r"\bnotice period\b", L):
        return _out(f, _a(ctx, "availability.notice_period"), "notice period")
    if re.search(r"\b(start date|when can you start|earliest start|availability to start)\b", L):
        return _out(f, _a(ctx, "availability.earliest_start"), "start date")
    if re.search(r"\b(overlap|working hours|hours)\b", L):
        return _out(f, _a(ctx, "availability.hours_overlap"), "hours overlap")
    if re.search(r"\bhow did you (hear|find|learn)\b|\bsource\b|\breferr(al|ed)\b", L):
        if "referr" in L and "how" not in L:
            return Resolution(SKIP, None, "no referral") if not f.required else _out(f, "No", "referral")
        val = {"linkedin_alert": "LinkedIn"}.get(ctx.source, "Job board" if ctx.source not in ("greenhouse", "lever", "ashby", "workable", "smartrecruiters") else "Company website")
        if f.options:
            for cand in (val, "Company website", "Careers page", "Job board", "Online", "Other"):
                o = pick_option(f.options, cand)
                if o:
                    return Resolution(SELECT, o, "how did you hear")
        return _out(f, val, "how did you hear")
    if re.search(r"\b(currently employed|are you employed)\b", L):
        return _out(f, "Yes", "currently employed (CV: Present)")

    # ---- open questions -------------------------------------------------------------
    if f.tag == "textarea" or (f.type in ("text", "") and len(f.label) > 40):
        if not f.required:
            return Resolution(SKIP, None, "optional open question")
        if ctx.free_text:
            draft = ctx.free_text(f.label)
            if draft:
                return Resolution(FILL, draft, "LLM draft (fact-checked)")
        return Resolution(BLOCK, None, records.OPEN_QUESTION)
    if f.required:
        return Resolution(BLOCK, None, records.UNRECOGNISED)
    return Resolution(SKIP, None, "optional, unrecognised")


def sensitive(question: str, field_type: str = "", options: list[str] | None = None) -> bool:
    """Whether a form question is sensitive (work authorization, compensation, relocation, nationality, demographics,
    criminal history, attestations and the like), by the same classification that decides what to put in a field."""
    blank = Context(answers={}, contact={}, cv_path="", cover_path=None, source="", approved={})
    tag = "select" if options else "textarea" if field_type == "textarea" else "input"
    return resolve(Field("", tag, field_type, question, True, list(options or [])), blank).sensitive
