"""Location tags: where the employer hires, read by rules from a Job's location field, workplace and description
(no AI, nothing stored). Each tag carries the posting's own words, in their original case.

  National          a Brazil-based role: a Brazilian location, a Brazilian entity, or a CLT/PJ contract, and the
                    employer hires nowhere else
  International     an employer abroad hiring remotely: from LATAM, anywhere, the US, or through a contractor or
                    employer-of-record arrangement
  Remote: Brazil    the posting says the employer hires remotely from Brazil
  Remote: LATAM     ... from Latin America (LATAM, South America, the Americas)
  Remote: US        ... from the US; shown only when the Job passes Eligibility (US-only Jobs stay filtered out)
  Remote: anywhere  ... from anywhere in the world

At most one of National and International; neither, and no Remote tag, when the posting doesn't say.
Eligibility's own term lists are reused, and its verdicts are unchanged by this module.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..textutil import as_written, fold_map
from .eligibility import BR_CITIES, DESC_POSITIVE_WEAK, GLOBAL_TERMS, LATAM_TERMS, OFFICE_WORDS, US_STATES, _snippet

NATIONAL, INTERNATIONAL = "National", "International"
BRAZIL, LATAM, US, ANYWHERE = "Remote: Brazil", "Remote: LATAM", "Remote: US", "Remote: anywhere"
ORDER = [NATIONAL, INTERNATIONAL, BRAZIL, LATAM, US, ANYWHERE]


@dataclass(frozen=True)
class Tag:
    name: str
    evidence: str  # the posting's own words behind it, in plain words


def _alt(terms) -> str:
    return "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))


# what names each place, in folded text (lower case, no accents)
PLACES = {
    BRAZIL: rf"brazil|brasil|{_alt(BR_CITIES)}",
    LATAM: _alt(t for t in LATAM_TERMS if t != "amer"),  # "amer" alone is too loose in running text
    US: r"united states(?: of america)?|u\.s\.a\.?|u\.s\.|usa|us",
}
LOCATION_PLACES = {**PLACES, BRAZIL: PLACES[BRAZIL] + "|br", LATAM: _alt(LATAM_TERMS)}
ANYWHERE_LOCATION = _alt(GLOBAL_TERMS)
REMOTE = r"\b(?:remote(?:ly)?|remot[oa])\b"
HIRING = (r"\b(?:hire|hires|hiring|recruit(?:ing)?|employ(?:ing)?|candidates?|applicants?|team members?|"
          r"contractors?|talent|people)\b")


def _region(place: str) -> str:
    return rf"(?<![a-z0-9])(?:the\s+)?(?P<place>{place})(?![a-z0-9])"


def _said(place: str) -> list[str]:
    """How a description says the employer hires (remotely) from a place."""
    where = _region(place)
    return [rf"{REMOTE}[^.\n]{{0,30}}?{where}",                                     # remote (LATAM), remote in Brazil
            rf"{HIRING}[^.\n]{{0,60}}?\b(?:in|from|across|throughout|based in|located in)\s+{where}",
            rf"{where}[\s-]based\b",
            rf"\bopen to (?:candidates|applicants|people)?\s*(?:in|from|across)?\s*{where}"]


ANYWHERE_SAID = [r"\bwork from anywhere\b", r"\banywhere in the world\b",
                 rf"{REMOTE}[\s,(-]*(?:worldwide|globally)\b",
                 rf"{HIRING}[^.\n]{{0,40}}?\b(?:from|in)\s+(?:any\s+country|anywhere)\b(?!\s+in\s+(?!the world))"]
NATIONAL_SAID = [r"\bclt\b", r"\bpj\b[^.\n]{0,20}\bcontra", r"\bcontra[a-z]*\s+(?:clt|pj)\b",
                 r"\b(?:brazil|brasil)(?:ian)?\s+(?:entity|subsidiary|legal entity)\b"]
ABROAD_SAID = [DESC_POSITIVE_WEAK[-1][0]]  # an employer of record or contractor arrangement (Eligibility's words)


def _location_says(location: str, place: str) -> bool:
    folded, where = fold_map(location)
    for m in re.finditer(_region(place), folded):
        if _real(location, where, m):
            return True
    return False


def _real(original: str, where: list[int], m: re.Match) -> bool:
    """A match of a place, but not "us" in running text (only "US" as written names the country)."""
    found = as_written(original, where, *m.span("place"))
    return found.lower() not in ("us", "u.s.", "usa", "u.s.a.", "u.s.a") or found.upper() == found


def _description_says(description: str, folded: str, where: list[int], patterns: list[str]) -> str | None:
    """The posting's words where the description says it (a snippet in its original case), or None."""
    for pattern in patterns:
        for m in re.finditer(pattern, folded):
            if "place" in m.re.groupindex and not _real(description, where, m):
                continue
            return f"The posting says: {_snippet(description, where, m)}"
    return None


def tags(location: str | None, workplace: str | None, description: str | None, verdict: str | None) -> list[Tag]:
    """A Job's location tags, in the board's order, from its location field, workplace and description; `verdict` is
    its Eligibility (Remote: US shows only when it isn't INELIGIBLE)."""
    loc, desc = location or "", description or ""
    loc_folded = fold_map(loc)[0]
    folded, where = fold_map(desc)
    on_location = f"Location on the posting: {loc}"
    work = (workplace or "").lower()
    loc_remote = bool(re.search(REMOTE, loc_folded))
    listed_remote = loc_remote or "remote" in work  # the location fields say it's remote
    office = not loc_remote and (any(w in loc_folded for w in OFFICE_WORDS) or work in ("hybrid", "onsite", "on-site"))
    said_remote = bool(re.search(rf"(?<!not )(?<!non-)(?<!non ){REMOTE}", folded))  # but never "not remote"
    remote = not office and (listed_remote or said_remote)  # the posting says remote somewhere
    listed = on_location if loc_remote else f"{on_location} (listed as remote)"
    us_states = set(re.findall(r",\s*([A-Z]{2})\b", loc)) & US_STATES

    found: dict[str, str] = {}
    if remote:
        for name, place in PLACES.items():
            if listed_remote and (_location_says(loc, LOCATION_PLACES[name]) or (name == US and us_states)):
                found[name] = listed
            else:
                said = _description_says(desc, folded, where, _said(place))
                if said:
                    found[name] = said
        if listed_remote and re.search(rf"(?<![a-z0-9])(?:{ANYWHERE_LOCATION})(?![a-z0-9])", loc_folded):
            found[ANYWHERE] = listed
        else:
            said = _description_says(desc, folded, where, ANYWHERE_SAID)
            if said:
                found[ANYWHERE] = said
    if verdict == "INELIGIBLE":
        found.pop(US, None)  # US-only Jobs stay filtered out: never a Remote: US tag on them

    abroad = next((found[n] for n in (LATAM, ANYWHERE, US) if n in found), None) \
        or _description_says(desc, folded, where, ABROAD_SAID)
    if abroad:
        found[INTERNATIONAL] = abroad
    elif _location_says(loc, LOCATION_PLACES[BRAZIL]):
        found[NATIONAL] = on_location
    else:
        national = _description_says(desc, folded, where, NATIONAL_SAID) or found.get(BRAZIL)
        if national:
            found[NATIONAL] = national
    return [Tag(name, found[name]) for name in ORDER if name in found]
