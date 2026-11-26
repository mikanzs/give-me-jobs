"""Hard filter: can someone living in Brazil actually be hired for this role?

Statuses
  ELIGIBLE    explicit Brazil/LATAM/South America/Americas, or structured 'Worldwide' with no exclusions found
  LIKELY      remote and Brazil-friendly signals, but not explicit  -> review queue (LLM may upgrade with a verbatim quote)
  UNCLEAR     says remote, nothing about where                      -> review queue
  INELIGIBLE  restricted to other countries/regions, office attendance or relocation required
Only ELIGIBLE jobs can be applied to autonomously. "Remote" alone is never enough.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .. import records
from ..textutil import fold

BR_CITIES = ["sao paulo", "rio de janeiro", "brasilia", "belo horizonte", "curitiba", "florianopolis", "porto alegre",
             "recife", "campinas", "salvador", "fortaleza", "goiania", "manaus", "belem", "sao luis"]  # large cities
LATAM_TERMS = ["latam", "latin america", "latinoamerica", "america latina", "south america", "latin american",
               "south american", "americas", "the americas", "amer", "lacs", "lac region"]
GLOBAL_TERMS = ["worldwide", "anywhere", "global", "work from anywhere", "anywhere in the world", "all countries",
                "any country", "international"]
OTHER_COUNTRIES = ["united states", "usa", "u.s.", "us", "canada", "united kingdom", "uk", "england", "ireland",
                   "germany", "france", "spain", "portugal", "netherlands", "belgium", "switzerland", "austria", "italy",
                   "poland", "romania", "ukraine", "sweden", "norway", "denmark", "finland", "estonia", "czech",
                   "india", "philippines", "pakistan", "vietnam", "indonesia", "australia", "new zealand", "singapore",
                   "japan", "korea", "china", "israel", "uae", "dubai", "south africa", "nigeria", "kenya", "egypt",
                   "mexico", "colombia", "argentina", "chile", "peru", "uruguay", "costa rica", "ecuador", "guatemala",
                   "paraguay", "bolivia", "panama", "dominican republic", "venezuela", "el salvador", "honduras"]
OTHER_REGIONS = ["emea", "europe", "european union", "eu", "apac", "asia", "north america", "na", "oceania",
                 "middle east", "africa", "cet", "cest", "uk & ireland", "dach", "nordics", "us & canada"]
US_STATES = {"CA", "NY", "TX", "WA", "IL", "CO", "FL", "GA", "OR", "NJ", "VA", "NC", "AZ", "UT", "MI", "OH", "MN",
             "TN", "WI", "IN", "MO", "MD", "CT", "KY", "NV", "OK", "KS", "IA", "NE", "ID", "NM", "NH", "VT", "ME",
             "RI", "DE", "HI", "AK", "WV", "WY", "ND", "SD", "LA", "AR", "DC"}

_REGION_ALT = r"(?:the\s+)?(?:u\.?s\.?a?\.?|united states|canada|uk|united kingdom|england|europe|the eu|eu|emea|apac|india|germany|spain|portugal|france|netherlands|ireland|poland|israel|australia|mexico|colombia|argentina|chile|north america|us or canada|us/canada|us and canada)"
HARD_NEGATIVE = [
    (rf"\b(?:must|need to|needs to|required to|have to|should)\s+(?:be\s+)?(?:currently\s+)?(?:located|based|reside|residing|live|living|a resident)\s+(?:in|within)\s+({_REGION_ALT})\b", "must be located in {0}"),
    (rf"\b(?:only|exclusively)\s+(?:open|available|accepting\s+applications?|considering\s+candidates)\s+(?:to|for|from)?\s*(?:candidates|applicants|residents|people)?\s*(?:based|located|residing)?\s*(?:in|within)\s+({_REGION_ALT})\b", "only open to {0}"),
    (r"\b((?:us|u\.s\.|usa|united states|canada|uk|eu|emea|europe|apac)[\s-]+only)\b", "{0}"),
    (rf"\b(?:legally\s+)?(?:authori[sz]ed|eligible)\s+to\s+work\s+in\s+({_REGION_ALT})\b", "requires work authorization: {0}"),
    (r"\brelocat(?:e|ion)\b[^.\n]{0,40}\b(?:required|mandatory|is a must|needed|expected)\b", "relocation required"),
    (r"\bwilling(?:ness)?\s+to\s+relocate\b", "relocation expected"),
    (r"\b(?:not|unable to)\s+(?:able\s+to\s+)?(?:hire|consider|sponsor)[^.\n]{0,40}\boutside\s+(?:of\s+)?(?:the\s+)?(us|u\.s\.|united states|uk|eu|europe|canada)\b", "cannot hire outside {0}"),
]
OFFICE_NEGATIVE = [
    r"\b(?:\d|one|two|three|four)\s+days?\s+(?:a|per|each)\s+week\s+(?:in|at)\s+(?:the|our)\s+office\b",
    r"\bin[\s-]office\s+(?:requirement|presence|attendance)\b",
    r"\bthis (?:is|role is) (?:an? )?(?:hybrid|on[\s-]?site|in[\s-]office)\b",
    r"\bhybrid (?:role|position|model|schedule)\b",
]
DESC_POSITIVE_STRONG = [
    r"\b(?:hire|hiring|recruit|employ|candidates?|applicants?|team members?|contractors?)\b[^.\n]{0,60}\b(?:in|from|across|throughout|based in|located in)\s+(?:brazil|brasil|latam|latin america|south america|the americas)\b",
    r"\b(?:brazil|brasil|latam|latin america|south america)[\s-]based\b",
    r"\bopen to (?:candidates|applicants|people)?\s*(?:in|from|across)?\s*(?:brazil|latam|latin america|south america)\b",
    r"\bremote\s*(?:\(|-|–|,|from|in)?\s*(?:brazil|brasil|latam|latin america|south america)\b",
    r"\b(?:brazil|brasil)\b[^.\n]{0,40}\b(?:entity|eor|employer of record|clt|pj|contractor)\b",
]
DESC_POSITIVE_WEAK = [(r"\bbrazil\b|\bbrasil\b", "Brazil"), (r"\blatam\b|\blatin america\b|\bsouth america\b", "LATAM"),
                      (r"\b(?:utc|gmt)\s?[-−]\s?3\b|\bbrt\b", "UTC-3 time zone"),
                      (r"\bemployer of record\b|\beor\b|\bdeel\b|\bremote\.com\b|\boyster\b", "employer-of-record hiring")]
OFFICE_WORDS = ["hybrid", "on-site", "onsite", "on site", "in-office", "in office", "office-based"]


@dataclass
class Eligibility:
    status: str
    evidence: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        return records.eligibility_summary(self.status, self.evidence + self.notes)


def _has(text: str, term: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text))


def _snippet(text: str, m: re.Match, pad: int = 60) -> str:
    s, e = max(0, m.start() - pad), min(len(text), m.end() + pad)
    return "…" + text[s:e].replace("\n", " ").strip() + "…"


def check(location: str, workplace: str, description: str) -> Eligibility:
    loc_raw = location or ""
    loc = fold(loc_raw).replace("north america", "northamerica")  # so 'americas' doesn't match it
    wp = fold(workplace)
    desc = fold(description)
    ev: list[str] = []
    notes: list[str] = []

    loc_br = _has(loc, "brazil") or _has(loc, "brasil") or bool(re.search(r"(?<![a-z])br(?![a-z])", loc)) \
        or any(_has(loc, c) for c in BR_CITIES)
    loc_latam = any(_has(loc, t) for t in LATAM_TERMS)
    loc_global = any(_has(loc, t) for t in GLOBAL_TERMS)
    loc_remote = "remote" in loc or "remoto" in loc or wp == "remote" or "remote" in wp
    loc_office = any(w in loc for w in OFFICE_WORDS) or wp in ("hybrid", "onsite", "on-site", "in office")
    other = [c for c in OTHER_COUNTRIES if _has(loc, c)] + [r for r in OTHER_REGIONS if _has(loc, r)]
    if "northamerica" in loc:
        other.append("north america")
    states = {m for m in re.findall(r",\s*([A-Z]{2})\b", loc_raw)} & US_STATES
    if states:
        other.append("US state " + "/".join(sorted(states)))

    hard_neg = []
    for pat, label in HARD_NEGATIVE:
        m = re.search(pat, desc)
        if m:
            region = m.group(1) if m.lastindex else ""
            hard_neg.append(label.format(region.strip()) + f" [{_snippet(desc, m)}]")
    office_neg = [_snippet(desc, m) for p in OFFICE_NEGATIVE for m in [re.search(p, desc)] if m]
    strong_pos = [_snippet(desc, m) for p in DESC_POSITIVE_STRONG for m in [re.search(p, desc)] if m]
    weak_pos = [label for p, label in DESC_POSITIVE_WEAK if re.search(p, desc)]

    if re.search(r"\b(?:pst|pt|pacific time)\b[^.\n]{0,40}\b(?:hours|overlap|time ?zone)\b", desc):
        notes.append("expects Pacific-time overlap (BRT is UTC-3; 9-17 PT = 13-21 BRT)")

    # 1) Office attendance / relocation
    if loc_office and not (loc_remote and (loc_br or loc_latam or loc_global)):
        return Eligibility("INELIGIBLE", [f"office attendance in location field: '{loc_raw}'"], notes)
    if office_neg and not (loc_br or loc_latam):
        return Eligibility("INELIGIBLE", ["office attendance required " + office_neg[0]], notes)

    # 2) Explicit Brazil / LATAM in the structured location
    if loc_br or loc_latam:
        ev.append(f"location field: '{loc_raw}'")
        if loc_br and not loc_remote and not loc_latam:
            if wp in ("", "unspecified"):
                return Eligibility("LIKELY", ev, notes + ["Brazil location but remote status not stated"])
        if hard_neg and not loc_br:
            return Eligibility("UNCLEAR", ev + hard_neg, notes + ["LATAM location contradicts description"])
        return Eligibility("ELIGIBLE", ev + strong_pos[:1], notes)

    # 3) Restricted to other countries/regions
    if other and not loc_global:
        if strong_pos:
            return Eligibility("LIKELY", [f"location field: '{loc_raw}'"] + strong_pos[:1],
                               notes + ["location lists other countries but description mentions Brazil/LATAM hiring"])
        return Eligibility("INELIGIBLE", [f"location restricted to: {', '.join(sorted(set(other)))}"], notes)

    if hard_neg:
        return Eligibility("INELIGIBLE", hard_neg[:2], notes)

    # 4) Worldwide
    if loc_global:
        ev.append(f"location field: '{loc_raw}'")
        if other:
            notes.append(f"also lists {', '.join(sorted(set(other)))}")
            return Eligibility("LIKELY", ev, notes)
        return Eligibility("ELIGIBLE", ev + (strong_pos[:1] or ["no country restriction found in description"]), notes)

    # 5) Remote with no location detail
    if strong_pos:
        return Eligibility("ELIGIBLE", strong_pos[:1], notes)
    if loc_remote or "remote" in desc:
        if weak_pos:
            return Eligibility("LIKELY", [f"remote; description mentions: {', '.join(weak_pos[:3])}"], notes)
        return Eligibility("UNCLEAR", ["says remote but not where candidates may live"], notes)
    return Eligibility("UNCLEAR", ["no remote or location information"], notes)
