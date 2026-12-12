"""Hard filter: can someone living in Brazil actually be hired for this role?

Statuses
  ELIGIBLE    explicit Brazil/LATAM/South America/Americas, or structured 'Worldwide' with no exclusions found
  LIKELY      remote and Brazil-friendly signals, but not explicit  -> review queue (LLM may upgrade with a verbatim quote)
  UNCLEAR     says remote, nothing about where                      -> review queue
  INELIGIBLE  restricted to other countries/regions, excludes Brazil/LATAM, office attendance or relocation required
Only ELIGIBLE jobs can be applied to autonomously. "Remote" alone is never enough.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import NamedTuple

from .. import records
from ..textutil import as_written, fold, fold_map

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
    (rf"\b(?:must|need to|needs to|required to|have to|should)\s+(?:be\s+)?(?:currently\s+)?(?:located|based|reside|residing|live|living|a resident)\s+(?:in|within)\s+({_REGION_ALT})\b", "Must be located in {0}"),
    (rf"\b(?:only|exclusively)\s+(?:open|available|accepting\s+applications?|considering\s+candidates)\s+(?:to|for|from)?\s*(?:candidates|applicants|residents|people)?\s*(?:based|located|residing)?\s*(?:in|within)\s+({_REGION_ALT})\b", "Only open to {0}"),
    (r"\b((?:us|u\.s\.|usa|united states|canada|uk|eu|emea|europe|apac)[\s-]+only)\b", "Says {0}"),
    (rf"\b(?:legally\s+)?(?:authori[sz]ed|eligible)\s+to\s+work\s+in\s+({_REGION_ALT})\b", "Requires work authorization in {0}"),
    (r"\brelocat(?:e|ion)\b[^.\n]{0,40}\b(?<!\bif )(?<!\bas )(?<!\bwhen )(?<!\bwhere )"  # not "if needed": support
     r"(?:required|mandatory|is a must|needed|necessary|expected)\b", "Requires relocation"),
    (r"\b(?:must|need to|needs to|required to|have to|has to|expected to)\s+relocate\b", "Requires relocation"),
    (r"\bwilling(?:ness)?\s+to\s+relocate\b", "Expects relocation"),
    (r"\b(?:not|unable to)\s+(?:able\s+to\s+)?(?:hire|consider|sponsor)[^.\n]{0,40}\boutside\s+(?:of\s+)?(?:the\s+)?(us|u\.s\.|united states|uk|eu|europe|canada)\b", "Can't hire outside {0}"),
]
WAIVABLE = ("Requires relocation", "Expects relocation")  # read only where the posting's words don't waive them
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
EMPLOYER_OF_RECORD = r"\bemployer of record\b|\beor\b|\bdeel\b|\bremote\.com\b|\boyster\b"  # hiring through one
DESC_POSITIVE_WEAK = [(r"\bbrazil\b|\bbrasil\b", "Brazil"), (r"\blatam\b|\blatin america\b|\bsouth america\b", "LATAM"),
                      (r"\b(?:utc|gmt)\s?[-−]\s?3\b|\bbrt\b", "UTC-3 time zone"),
                      (EMPLOYER_OF_RECORD, "employer-of-record hiring")]
OFFICE_WORDS = ["hybrid", "on-site", "onsite", "on site", "in-office", "in office", "office-based"]
OFFICE_WORKPLACES = ("hybrid", "onsite", "on-site", "in office")


def alternatives(terms) -> str:
    """A regex alternation of terms, longest first (so "latin american" wins over "latin america")."""
    return "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))


def region(places: str) -> str:
    """Where folded text names one of `places` (a regex alternation) as a whole word, as the group "place"."""
    return rf"(?<![a-z0-9])(?:the\s+)?(?P<place>{places})(?![a-z0-9])"


# what names Brazil or LATAM in folded text (lower case, no accents)
BRAZIL_NAMES = "brazil|brasil"
BRAZIL_PLACES = rf"{BRAZIL_NAMES}|{alternatives(BR_CITIES)}"
LATAM_PLACES = alternatives(t for t in LATAM_TERMS if t != "amer")  # "amer" alone is too loose in running text
# a location field may also write "BR" or "AMER"
LOCATION_BRAZIL, LOCATION_LATAM = BRAZIL_PLACES + "|br", alternatives(LATAM_TERMS)
# what can exclude the Candidate's whole country or region: excluding a city ("outside São Paulo") doesn't
HOME_SAID, LOCATION_HOME = rf"{BRAZIL_NAMES}|{LATAM_PLACES}", rf"{BRAZIL_NAMES}|br|{LOCATION_LATAM}"

# What excludes or negates a place, only where the words govern the place itself (precision over recall: a false
# exclusion hides a good Job). Said before the place, up to it ("$"):
#   "except / excluding / hire outside (of) [the] Brazil", also as a later item of the excluded list ("except the US
#   and Brazil", "excluding Canada, Brazil"), never across "including" or "welcome"; but never "don't hire outside
#   Brazil" (a double negation: only there)
#   "not open to / not hiring / can't hire [candidates] (in|from) Brazil"
#   "no candidates (from|in) Brazil", "no Brazil candidates" (with the words after it)
# Said after the place, from it ("^"): "Brazil is excluded", "LATAM candidates are not eligible".
_ITEM = r"(?!(?:including|incl|welcome|and|or)\b)[a-z.&'-]+"
_LISTED = rf"(?:(?:the\s+)?{_ITEM}(?:\s+{_ITEM}){{0,2}}\s*(?:,\s*(?:and\s+|or\s+)?|\s+(?:and|or)\s+|/\s*)){{0,3}}"
_WHO = r"(?:\s+(?:candidates|applicants|applications|people|residents|anyone|hires|one))?"
_WHERE = r"(?:\s+(?:in|from|for|to|based in|located in|residing in|living in))?"
_REFUSED = (r"\b(?:not open to|not available(?:\s+(?:to|in|for))?|not hiring|not accepting|(?:cannot|can't|can not|"
            r"unable to|do not|don't|does not|doesn't|will not|won't)\s+(?:hire|consider|accept))")
# "outside" excludes only where it is said of the hiring scope ("we hire remotely outside of LATAM"), never of who
# applies or works ("candidates outside LATAM are welcome", "working outside Brazil is fine") or where a team is
# ("our team is mostly outside Brazil"); the hiring verb may name whom ("we hire people outside LATAM")
_OUTSIDE = rf"\b(?:anywhere|worldwide|globally|remote|remotely|(?:hire|hires|hiring){_WHO})\s+outside"
_UPTO = rf"(?:\s+of)?\s+{_LISTED}(?:the\s+)?$"  # from "outside" or "except" up to the place
EXCLUDED_BEFORE = [
    rf"\b(?:except|excluding|excludes?|excluded)(?:\s+(?:in|from|for))?{_UPTO}",
    rf"{_OUTSIDE}{_UPTO}",
    rf"{_REFUSED}{_WHO}{_WHERE}\s+(?:the\s+)?$",
    rf"\bno\s+(?:candidates|applicants|hires|one|hiring)\s+(?:from|in|based in|located in)\s+(?:the\s+)?$",
]
ONLY_THERE = rf"{_REFUSED}{_WHO}\s+outside{_UPTO}"  # "we don't hire outside Brazil": a double negation, only there
# "We hire outside LATAM and relocate hires to São Paulo": those outside it move, so the place itself is welcome
MOVES = r"\b(?:relocat\w*|move|moving)\b"
NO_PLACE = r"\bno\s+(?:the\s+)?$"  # "no US candidates": with NO_WHO after the place
NO_WHO = r"^(?:[\s-]based)?\s+(?:candidates|applicants|residents|hires)\b"
EXCLUDED_AFTER = (r"^(?:[\s-]based)?(?:\s+(?:candidates|applicants|residents|hires))?\s+(?:is|are)\s+"
                  r"(?:excluded|not eligible|not supported|not included)\b")


_SENTENCE_END = re.compile(r"[.;!?\n]")


def negated(folded: str, start: int, end: int | None = None) -> bool:
    """Whether the place said from `start` to `end` (in folded text) is excluded or negated by the words that govern
    it; without `end`, only by the words before it."""
    # the sentence around the place, read from the text next to it, not the whole posting once per place: the last
    # 160 characters of the sentence before it are within the 161 characters before it
    before = _SENTENCE_END.split(folded[max(0, start - 161):start])[-1][-160:]
    if re.search(ONLY_THERE, before):
        return False
    after_at = start if end is None else end
    stop = _SENTENCE_END.search(folded, after_at)
    rest = folded[after_at:stop.start() if stop else len(folded)]
    if re.search(rf"{_OUTSIDE}{_UPTO}", before) and re.search(MOVES, rest):
        return False
    if any(re.search(p, before) for p in EXCLUDED_BEFORE):
        return True
    after = rest if end is not None else None
    return after is not None and bool(re.search(EXCLUDED_AFTER, after)
                                      or (re.search(NO_PLACE, before) and re.search(NO_WHO, after)))


# What waives a requirement (relocation, office attendance): it binds the Candidate only where it is unconditional
# and unhedged. Precision over recall: a wrongly read requirement hides a good Job.
#   negated, just before it or inside it: "No relocation needed", "Relocation is not required", "You don't need to
#   relocate", "Nobody needs to relocate", "No in-office requirement"
#   hedged, before it in its clause or inside it: "You may need to relocate", "Relocation may be required"; or
#   anywhere in its sentence: "… later", "… occasionally", "… if needed"
#   conditional on not being where the Candidate lives, anywhere in its sentence: "If you are not in Brazil, …",
#   "Candidates outside LATAM …", "For candidates not in Brazil …", "Unless you are based in LATAM, …"
#   to the Candidate's home: "relocate to Brazil", "Relocation to São Paulo required"
_NOT = r"(?:\b(?:no|not|never|without|nobody|none)|n['’]t)"
WAIVED_BEFORE = rf"{_NOT}\s+(?:[a-z]+\s+)?$"  # one word may come between: "will not be required to relocate"
WAIVED_INSIDE = rf"{_NOT}\b"
HEDGED_BEFORE = r"\b(?:may|might|could|possibly|perhaps|eventually)\b"
HEDGED = (r"\b(?:later|occasionally|eventually|in the future|from time to time)\b|"
          r"\b(?:if|where|when|as)\s+(?:needed|necessary|required|applicable|desired|preferred)\b|"
          r"\bif\s+you\s+(?:wish|want|prefer|choose|like)\b")  # "relocation support if needed" is an offer
# a condition that leaves the Candidate out: it names their home as where the requirement doesn't apply ("If you are
# not in Brazil, …", "Candidates outside LATAM …", "Unless you are based in LATAM, …"). One that holds for them too
# binds them: "If hired, …", "Those hired …", "… for candidates outside the US" (Brazil is outside the US).
_HOME = rf"(?<![a-z0-9])(?:the\s+)?(?:{HOME_SAID}|{alternatives(BR_CITIES)})(?![a-z0-9])"  # region(), unnamed
CONDITIONAL = (rf"(?:\bnot\s+(?:[a-z]+\s+){{0,2}}?(?:in|from|within)|\boutside(?:\s+of)?)\s+{_HOME}|"
               rf"\bunless\s+(?:[a-z']+\s+){{0,4}}?(?:in|from|within)\s+{_HOME}")
TO_HOME = (r"\b(?:relocat\w*|move|moving)\s+(?:[a-z]+\s+){0,3}?(?:to|in|within)\s+"
           + region(rf"{HOME_SAID}|{alternatives(BR_CITIES)}"))


# Where the posting itself places a remote role: its location line ("Remote - USA", "US - Remote", "Location: Remote,
# USA", "Remote within Canada or United States") or who it looks for ("someone located in the U.S.", "talent
# currently based in India"). Some boards write a generic location field ("Anywhere in the World", "Remote")
# whatever the posting says, so this outweighs it. Never a mention that doesn't place the role: "US$ 755 million",
# "US-based stakeholders", "travel to the USA", "US Pay Range", "US time zones", "a remote US company", "candidates
# based in the US will be paid in USD"; and "us" counts only when written "US".
_ELSEWHERE = region(alternatives([*OTHER_COUNTRIES, "u.s.a.", *(r for r in OTHER_REGIONS if r != "na")]))
_SEP = r"\s*[-–—,:;|(/]\s*"
_SEEKS = r"(?:looking for|seeking|hiring|hire|consider|considering|open to|accepting)"
PLACED_ELSEWHERE = [
    rf"\bremote(?:ly)?(?:{_SEP}|\s+)(?:(?:any|within|in|from\s+anywhere\s+in|anywhere\s+in)[\s,]+)?{_ELSEWHERE}",
    rf"(?:^|[\n;|,(/]|\s[-–—]\s|-)\s*{_ELSEWHERE}{_SEP}remote\b",
    rf"\b(?:{_SEEKS}\s+(?:someone|candidates?|applicants?|talent|people)|you(?:\s+are|'re|\s+must be|\s+need to be))"
    rf"\s+(?:who\s+(?:is|are)\s+)?(?:currently\s+)?(?:located|based|residing|living)\s+in\s+{_ELSEWHERE}",
]
_AND_ELSEWHERE = rf"\s*(?:,|/|&|\||\bor\b|\band\b)\s*(?:remote\s+)?{_ELSEWHERE}"  # a later place of the same list
# what a place said of something other than where the role is: "US time zones", "US/EU hours", "US-headquartered"
_OF_SOMETHING_ELSE = (r"^(?:\s*\(?\s*|-|\s+)(?:time\s*zones?|timezones?|hours|business|working|company|companies|"
                      r"headquarter\w*|hq|based|team|teams|clients?|customers?|market|entity|holidays?|benefits?|"
                      r"salary|pay|payroll|dollars?)\b")
# the posting says it hires anywhere, which a location line naming one country leaves uncertain
HIRES_ANYWHERE = (r"\b(?:hire|hires|hiring|recruit\w*|open|available)\s+(?:[a-z]+\s+){0,2}?"
                  r"(?:anywhere|worldwide|globally|internationally|in any country|from any country)\b"
                  r"(?!\s+(?:in|within|across)\b)")


class Placed(NamedTuple):
    """Where a posting's own words place a role (see `placed_elsewhere`)."""
    places: str  # as written, in the order written: "Canada, United States"
    said: str  # the posting's words around the first
    home_too: bool  # a line saying it also names Brazil, LATAM or the Americas ("Remote - US or LATAM", "AMER")


def _lowercase_us(written: str) -> bool:
    """Whether a place found as "us" is the pronoun ("join us") rather than the country (written "US")."""
    return fold(written) == "us" and written != "US"


def placed_elsewhere(original: str, folded: str, where: list[int]) -> Placed | None:
    """Where the posting's own words place the role, when that is another country or region; None when they say
    nowhere."""
    places, first, home_too = [], None, False
    for pattern in PLACED_ELSEWHERE:
        for m in re.finditer(pattern, folded):
            written = as_written(original, where, *m.span("place"))
            clause = re.split(r"[.;!?\n]", folded[:m.start("place")])[-1]
            if _lowercase_us(written) or re.search(rf"{_NOT}|\bunable\b", clause):
                continue
            listed, end = [(m.start("place"), written)], m.end()
            while more := re.compile(_AND_ELSEWHERE).match(folded, end):
                listed.append((more.start("place"), as_written(original, where, *more.span("place"))))
                end = more.end()
            if re.match(_OF_SOMETHING_ELSE, folded[end:]):
                continue
            first = m if first is None or m.start() < first.start() else first
            for at, place in listed:
                if fold(place) not in [fold(p) for _, p in places] and not _lowercase_us(place):
                    places.append((at, place))
            line = folded[folded.rfind("\n", 0, m.start()) + 1:].split("\n")[0]
            home_too = home_too or bool(re.search(region(LOCATION_HOME), line))
    if first is None:
        return None
    return Placed(", ".join(p for _, p in sorted(places)), snippet(original, where, first), home_too)


def waived(folded: str, start: int, end: int) -> bool:
    """Whether the requirement said from `start` to `end` (in folded text) doesn't bind the Candidate: negated,
    hedged, conditional, or a move to the Candidate's home."""
    clause = re.split(r"[.;:!?,\n]", folded[:start])[-1]
    sentence_start = len(re.split(r"[.;!?\n]", folded[:start])[-1])
    sentence = folded[start - sentence_start:start] + re.split(r"[.;!?\n]", folded[start:])[0]
    return bool(re.search(WAIVED_BEFORE, clause) or re.search(WAIVED_INSIDE, folded[start:end])
                or re.search(HEDGED_BEFORE, clause) or re.search(HEDGED_BEFORE, folded[start:end])
                or re.search(HEDGED, sentence)
                or re.search(CONDITIONAL, sentence) or re.search(TO_HOME, sentence[sentence_start:]))


def required(pattern: str, folded: str) -> re.Match | None:
    """The first match of a requirement in folded text that its own words don't waive, or None."""
    return next((m for m in re.finditer(pattern, folded) if not waived(folded, m.start(), m.end())), None)


EXCLUDES = "Excludes {0}: {1}"  # evidence that the posting excludes Brazil or LATAM, with its words


def _excluded_home(location: str, description: str) -> str | None:
    """Evidence that the location field or the description excludes or negates Brazil or LATAM, or None."""
    for text, places, quote in ((location, LOCATION_HOME, lambda *_: on_location(location)),
                                (description, HOME_SAID, snippet)):
        folded, where = fold_map(text)
        for m in re.finditer(region(places), folded):
            if negated(folded, m.start("place"), m.end("place")):
                return EXCLUDES.format(as_written(text, where, *m.span("place")), quote(text, where, m))
    return None


@dataclass
class Eligibility:
    status: str
    evidence: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    # ELIGIBLE only on a generic location field ("Anywhere in the World"): the AI's "no" may lower it
    location_field_only: bool = False

    @property
    def summary(self) -> str:
        return records.eligibility_summary(self.status, self.evidence + self.notes)


def _has(text: str, term: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text))


def snippet(original: str, where: list[int], m: re.Match, pad: int = 60) -> str:
    """The posting's words around a match in its folded text (see textutil.fold_map), in their original case."""
    s, e = max(0, m.start() - pad), min(len(where), m.end() + pad)
    return "…" + as_written(original, where, s, e).replace("\n", " ").strip() + "…"


def _named(original: str, term: str) -> str:
    """How the location field writes a place it names (the term as found, in its original case)."""
    folded, where = fold_map(original)
    m = re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", folded)
    return as_written(original, where, *m.span()) if m else term


ON_LOCATION = "Location on the posting: {0}"  # evidence from the location field, as written
SAYS = "The posting says: {0}"  # evidence from the description: the posting's own words


def on_location(location: str) -> str:
    """Evidence from the posting's location field, as written."""
    return ON_LOCATION.format(location)


def says(words: str) -> str:
    """Evidence from the posting's description: its own words (a snippet or a quote)."""
    return SAYS.format(words)


AI_SAID_NO = "The AI read an office, relocation or country restriction in the posting"  # the AI lowered the verdict
AI_QUOTED = SAYS.format('"')  # the AI raised it, quoting the posting (a rules snippet starts with "…")


def ai_quoted(quote: str) -> str:
    """Evidence for a verdict the AI raised: its verbatim quote of the posting."""
    return SAYS.format(f'"{quote[:160]}"')


def by_ai(code: str | None, summary: str | None) -> bool:
    """Whether a stored Eligibility (its code and summary) is a verdict the AI gave, which only the AI can work out
    again."""
    return any(part.startswith(AI_QUOTED) or part == AI_SAID_NO for part in records.eligibility_evidence(code, summary))


def office(location: str | None, workplace: str | None) -> bool:
    """Whether the location field or the workplace asks for office attendance (hybrid, on-site, in office)."""
    return any(w in fold(location) for w in OFFICE_WORDS) or fold(workplace) in OFFICE_WORKPLACES


def us_states(location: str | None) -> set[str]:
    """The US states a location field names, by their two-letter codes ("San Francisco, CA")."""
    return set(re.findall(r",\s*([A-Z]{2})\b", location or "")) & US_STATES


STATE = "{0} (a US state)"


def _places(location: str, other: list[str]) -> str:
    """The places a location field names, as it writes them, in the order written."""
    named = []
    for term in other:
        place = term if term.endswith(STATE.format("")) else _named(location, term)
        if place.lower() not in [n.lower() for n in named]:
            named.append(place)
    folded = fold(location)
    return ", ".join(sorted(named, key=lambda n: folded.find(fold(n.split(" (")[0]))))


def check(location: str, workplace: str, description: str) -> Eligibility:
    loc_raw = location or ""
    loc = fold(loc_raw).replace("north america", "northamerica")  # so 'americas' doesn't match it
    wp = fold(workplace)
    desc, where = fold_map(description)
    ev: list[str] = []
    notes: list[str] = []

    loc_br = _has(loc, "brazil") or _has(loc, "brasil") or bool(re.search(r"(?<![a-z])br(?![a-z])", loc)) \
        or any(_has(loc, c) for c in BR_CITIES)
    loc_latam = any(_has(loc, t) for t in LATAM_TERMS)
    loc_global = any(_has(loc, t) for t in GLOBAL_TERMS)
    loc_remote = "remote" in loc or "remoto" in loc or wp == "remote" or "remote" in wp
    loc_office = office(loc_raw, workplace)
    other = [c for c in OTHER_COUNTRIES if _has(loc, c)] + [r for r in OTHER_REGIONS if _has(loc, r)]
    if "northamerica" in loc:
        other.append("north america")
    other += [STATE.format(s) for s in sorted(us_states(loc_raw))]

    hard_neg = []
    for pat, label in HARD_NEGATIVE:
        m = required(pat, desc) if label in WAIVABLE else re.search(pat, desc)
        if m:
            region = as_written(description, where, *m.span(1)) if m.lastindex else ""
            hard_neg.append(label.format(region.strip()) + f": {snippet(description, where, m)}")
    office_neg = [snippet(description, where, m) for p in OFFICE_NEGATIVE for m in [required(p, desc)] if m]
    strong_pos = [says(snippet(description, where, m))
                  for p in DESC_POSITIVE_STRONG for m in [re.search(p, desc)] if m]
    weak_pos = [label for p, label in DESC_POSITIVE_WEAK if re.search(p, desc)]

    if re.search(r"\b(?:pst|pt|pacific time)\b[^.\n]{0,40}\b(?:hours|overlap|time ?zone)\b", desc):
        notes.append("Expects overlap with Pacific time (9:00-17:00 Pacific is 13:00-21:00 in Brasília)")

    # 1) Office attendance / relocation
    if loc_office and not (loc_remote and (loc_br or loc_latam or loc_global)):
        return Eligibility("INELIGIBLE", [f"The location on the posting asks for office attendance: {loc_raw}"], notes)
    if office_neg and not (loc_br or loc_latam):
        return Eligibility("INELIGIBLE", ["The posting asks for office attendance: " + office_neg[0]], notes)

    # 2) Brazil or LATAM excluded ("Not open to candidates in Brazil", "Anywhere except Brazil", "excluding LATAM")
    excluded = _excluded_home(loc_raw, description or "")
    if excluded:
        return Eligibility("INELIGIBLE", [excluded], notes)

    # 3) Explicit Brazil / LATAM in the structured location
    if loc_br or loc_latam:
        ev.append(on_location(loc_raw))
        if loc_br and not loc_remote and not loc_latam:
            if wp in ("", "unspecified"):
                return Eligibility("LIKELY", ev, notes + ["A Brazil location, but it doesn't say whether the role is remote"])
        if hard_neg and not loc_br:
            return Eligibility("UNCLEAR", ev + hard_neg, notes + ["The description contradicts the LATAM location"])
        return Eligibility("ELIGIBLE", ev + strong_pos[:1], notes)

    # 4) Restricted to other countries/regions
    if other and not loc_global:
        if strong_pos:
            return Eligibility("LIKELY", [on_location(loc_raw)] + strong_pos[:1],
                               notes + ["The location names other countries, but the description mentions hiring "
                                        "in Brazil or LATAM"])
        return Eligibility("INELIGIBLE", [f"Only hires in: {_places(loc_raw, other)}"], notes)

    if hard_neg:
        return Eligibility("INELIGIBLE", hard_neg[:2], notes)

    # 5) A generic location field ("Anywhere in the World", "Remote", none) the posting's own words place elsewhere
    elsewhere = None if other else placed_elsewhere(description or "", desc, where)
    if elsewhere:
        if elsewhere.home_too or strong_pos or re.search(HIRES_ANYWHERE, desc):
            return Eligibility("LIKELY", list(dict.fromkeys([says(elsewhere.said)] + strong_pos[:1])),
                               notes + [f"Places the role in {elsewhere.places}, but also says it hires in Brazil, "
                                        "LATAM or anywhere"])
        return Eligibility("INELIGIBLE", [f"Only hires in: {elsewhere.places}", says(elsewhere.said)], notes)

    # 6) Worldwide
    if loc_global:
        ev.append(on_location(loc_raw))
        if other:
            notes.append(f"Also names: {_places(loc_raw, other)}")
            return Eligibility("LIKELY", ev, notes)
        if strong_pos:
            return Eligibility("ELIGIBLE", ev + strong_pos[:1], notes)
        return Eligibility("ELIGIBLE", ev + ["The description names no country restriction"], notes,
                           location_field_only=True)

    # 7) Remote with no location detail
    if strong_pos:
        return Eligibility("ELIGIBLE", strong_pos[:1], notes)
    if loc_remote or "remote" in desc:
        if weak_pos:
            return Eligibility("LIKELY", [f"Says remote, and the description mentions {', '.join(weak_pos[:3])}"], notes)
        return Eligibility("UNCLEAR", ["Says remote, but not where it hires from"], notes)
    return Eligibility("UNCLEAR", ["Says nothing about remote work or where it hires from"], notes)
