"""The ATS match as the board shows it: on a card (and a Latest search row), the percent with its label (an estimate,
or a rough estimate without the AI), how the employer's system would likely show it when that system is known, and
before → after tailoring; in the card detail, its full breakdown. Built from the stored ATS match explanation (see
ats_match.py, checks.py and ats_models.py), never worked out again here, and only once one has been calculated.
Everything here is in the glossary's words: stored codes, bullet ids and file names never leave this module."""
from __future__ import annotations

import re

from .. import ats_match, ats_models, checks
from ..cv import ats as cv_ats
from ..textutil import points
from . import chance


def native(ats: dict) -> str | None:
    """How the employer's system would likely show the match, in its own words; None when the system isn't known,
    has no words for it, or the match is only a rough estimate."""
    system = ats.get("system") or {}
    if not system.get("native_label") or not system.get("name"):
        return None
    return f"On {system['name']} this would likely show as {system['native_label']}"


def before_after(ats: dict) -> str | None:
    """The match before → after tailoring ("73% → 82% with the Tailored CV"); None until a Tailored CV has been
    matched (a CV used as it is has no "after")."""
    t = ats.get("tailoring") or {}
    if t.get("after") is None:
        return None
    return f"{t['before']}% → {t['after']}% with the Tailored CV"


TIERS = {  # what each tier means (Workday HiredScore's logic; see ats_match.tier)
    "A": "every Must-have met, and more than half the Nice-to-haves", "B": "every Must-have met",
    "C": "more than half the Must-haves met", "D": "half the Must-haves met, or fewer"}


def _tier(tier: str) -> str:
    """An ATS match's tier as the board names it ("Tier C")."""
    return f"Tier {tier}"


TONES = {"met": "good", "partly_met": "partial", "not_met": "bad", "unknown": "unknown"}  # how the page marks a rating
ROUGH_RATINGS = {"met": "in your CV", "not_met": "not in your CV"}


SURFACE = "Could be surfaced by tailoring: your Fact bank proves it, your CV doesn't name it"
UNPROVEN = "Your Fact bank doesn't prove it either"
ROUGH_GROUPS = {"must_have": "Keywords from the posting's requirements",
                "nice_to_have": "Keywords elsewhere in the posting"}


def _requirement(r: dict, rough: bool, references: dict[str, str]) -> dict:
    """One requirement: its skill, the posting's words, how the CV shows it and the evidence for that; and when the
    CV doesn't show it, whether a Tailored CV could surface it truthfully (with the Fact bank's proof) or the Fact bank
    can't prove it either."""
    words = (ROUGH_RATINGS.get(r["rating"]) if rough else None) or ats_match.RATING_WORDS[r["rating"]]
    out = {"skill": r["skill"], "rating": words, "tone": TONES[r["rating"]]}
    if r["quote"]:
        out["quote"] = r["quote"]
    evidence = ats_match.evidence("Your CV", r["evidence"], references)
    if r.get("surface"):
        out["note"] = SURFACE
        evidence += ats_match.evidence("Your Fact bank", r["proof"], references)
    elif r["kind"] == "must_have" and r["rating"] == "not_met" and "proof" in r and not r["proof"]:
        out["note"] = UNPROVEN
    out["evidence"] = evidence
    return out


def _requirements(ats: dict, references: dict[str, str]) -> list[dict]:
    """The requirements by kind (Must-haves, then Nice-to-haves; for a rough estimate, the posting's keywords from
    its requirements, then from elsewhere), each group with how many are met."""
    rough = ats_match.is_rough(ats)
    groups = []
    for kind in ats_match.WEIGHTS:
        group = [r for r in ats["requirements"] if r["kind"] == kind]
        if not group:
            continue
        met = sum(r["rating"] == "met" for r in group)
        groups.append({"name": (ROUGH_GROUPS if rough else ats_match.KIND_WORDS)[kind],
                       "met": f"{met} of {len(group)} {'in your CV' if rough else 'met'}",
                       "items": [_requirement(r, rough, references) for r in group]})
    return groups


CHECK_TONES = {"pass": "good", "warn": "partial", "fail": "bad", "unknown": "unknown",  # a check item's status
               "aligned": "good", "stretch": "partial", "mismatch": "bad",  # title & seniority
               "low": "good", "some": "partial", "high": "bad", "unchecked": "unknown"}  # CV readability risk
ITEM_WORDS = {"pass": "passed", "warn": "a risk", "fail": "failed", "unknown": "not resolved yet"}
WHERE_TO_ANSWER = re.compile(r" \(" + re.escape(checks.ANSWERS_FILE) + r"[^)]*\)")  # the file and keys, for the CLI


def _knockout_item(item: dict) -> dict:
    """One knockout requirement: what it is, the posting's words (for where you live, the Eligibility evidence),
    whether your answers meet it and the answer they hold (a time zone's name written with spaces, as people write
    it: "America/Sao Paulo"). The Application answer to give is named in plain words; the file and keys it lives
    under are left to the CLI."""
    out = {"label": checks.KNOCKOUT_LABELS[item["kind"]], "status": ITEM_WORDS[item["status"]],
           "tone": CHECK_TONES[item["status"]]}
    if item["quote"]:
        out["eligibility" if item["kind"] == "location" else "quote"] = item["quote"]
    out["detail"] = WHERE_TO_ANSWER.sub("", item["detail"])
    if item["answer_key"] and item["answer"] is not None:
        out["answer"] = item["answer"].replace("_", " ")
    return out


def _checks(found: dict) -> dict:
    """The Knockout, title & seniority and CV readability checks, each with its status in plain words."""
    knockout, title, readability = found["knockout"], found["title"], found["readability"]
    out = {"knockout": {"name": "Knockout check", "status": checks.KNOCKOUT_WORDS[knockout["status"]].capitalize(),
                        "tone": CHECK_TONES[knockout["status"]], "summary": knockout["summary"],
                        "items": [_knockout_item(i) for i in knockout["items"]]},
           "title": {"name": "Title & seniority", "status": checks.TITLE_WORDS[title["status"]].capitalize(),
                     "tone": CHECK_TONES[title["status"]], "detail": title["detail"]}}
    read = {"name": "CV readability", "status": readability["summary"][:1].upper() + readability["summary"][1:],
            "tone": CHECK_TONES[readability["status"]]}
    if readability["status"] != "unchecked":
        read["limits"] = checks.limits_text(readability["limits"])
        read["items"] = [{"label": i["label"], "status": ITEM_WORDS[i["status"]], "tone": CHECK_TONES[i["status"]],
                          "detail": i["detail"]} for i in readability["items"]]
    out["readability"] = read
    return out


RESEARCH = "the research note on how applicant tracking systems match candidates"


def _source(citation: str) -> str:
    """Where an ATS model comes from, in plain words: the research note and its section, never the note's file path
    (card-glance 02)."""
    section = ats_models.cited_section(citation)
    return f"{RESEARCH}, its {section} section" if section else RESEARCH


def _system(system: dict, rough: bool) -> dict:
    """The employer's system and the ATS model that applies to it: how it would likely show the match, how it scores,
    what it reads, its note, its tips, and how far its model is verified (with the research it comes from)."""
    out = {"headline": ats_models.headline(system, rough)}
    if system.get("note"):
        out["note"] = system["note"]
    if system.get("scoring"):
        scores = ats_models.SCORES.get(system["scores"], ats_models.SCORES["unknown"])
        out["scoring"] = f"{scores}: {system['scoring']}."
    if system.get("reads"):
        out["reads"] = f"What it reads: {system['reads']}{ats_models.FORM_ANSWERS.get(system['form_answers'], '')}."
    out["tips"] = list(system["tips"])
    cited = {**system, "citations": list(dict.fromkeys(_source(c) for c in system["citations"]))}
    out["verification"] = [line.strip() for line in ats_models._verification(cited)]
    return out


def _tailoring(ats: dict) -> dict:
    """The tailoring decision in plain words with its reasons, and once a Tailored CV has been matched, the match
    before → after (with the tiers) and which requirements read differently on it; or why there is no "after" yet."""
    t = ats["tailoring"]
    out = {}
    said = before_after(ats)
    if said:
        tailored = t["tailored"]
        tiers = f" · Tier {ats['tier']} → {tailored['tier']}" if ats["tier"] and tailored["tier"] else ""
        before = {r["skill"]: r["rating"] for r in ats["requirements"]}
        words = ats_match.RATING_WORDS
        out["before_after"] = said + tiers
        out["changed"] = [f"{r['skill']}: {words[before[r['skill']]]} → {words[r['rating']]}"
                          for r in tailored["requirements"] if before.get(r["skill"], r["rating"]) != r["rating"]]
    elif t.get("note"):
        out["before_after"] = f"{t['before']}% → no value yet"
        out["note"] = t["note"]
    out["decision"] = cv_ats.decision_words(t.get("decision"))
    out["reasons"] = list(t.get("reasons") or [])
    return out


def breakdown(ats: dict | None, references: dict[str, str]) -> dict | None:
    """The ATS match in the card detail, in full; None when none has been calculated. `references` (reference ->
    text, the Fact bank's now, see `Profile.references`) gives the words of what each rating cites."""
    if not ats:
        return None
    out = {"percent": ats["percent"], "label": ats["label"]}
    if ats["up_to"] != ats["percent"]:
        out["up_to"] = f"Up to {ats['up_to']}% if the unknowns are met"
    if ats["tier"]:  # card-glance 02: the tier as a card says it, then what it means
        out["tier"] = _tier(ats["tier"])
        out["tier_means"] = f"{_tier(ats['tier'])}: {TIERS[ats['tier']]}"
        out["chance"] = chance.of_ats(ats["tier"])
    said = native(ats)
    if said:
        out["native"] = said
    if ats.get("tailoring"):
        out["tailoring"] = _tailoring(ats)
    out["requirements"] = _requirements(ats, references)
    how = ats_match.HOW[ats["method"]]
    out["how"] = f"{how[:1].upper()}{how[1:]}; {points(ats['points'])} of {ats['out_of']} points."
    out["caveats"] = list(ats["caveats"])
    if ats.get("checks"):
        out["checks"] = _checks(ats["checks"])
    if ats.get("system"):
        out["system"] = _system(ats["system"], ats_match.is_rough(ats))
    return out


def summary(ats: dict | None) -> dict | None:
    """The ATS match on a card or a Latest search row; None when none has been calculated."""
    if not ats:
        return None
    out = {"percent": ats["percent"], "label": ats["label"]}
    if ats["tier"]:  # card-glance 02: the tier stays in the text next to the color its chance gives
        out["tier"] = _tier(ats["tier"])
        out["chance"] = chance.of_ats(ats["tier"])
    for key, said in (("native", native(ats)), ("tailoring", before_after(ats))):
        if said:
            out[key] = said
    return out
