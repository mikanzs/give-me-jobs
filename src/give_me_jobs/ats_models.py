"""ATS models: what is known, from the vendors' own documentation, about how each applicant tracking system reads,
filters and ranks candidates, kept as data (config/ats_models.yaml, citing the ATS candidate-matching research note).

The Job's system picks its model; an unknown or unmodelled system gets the general model, and a model may hand its
estimate to another one (`estimate_with`: iCIMS and Gupy rank against the applicant pool, so the general rules apply).
The model that applies labels the ATS match in the system's own vocabulary ("on Greenhouse this would likely show as
Good") and gives its verification status; the system's own file limits (for the readability check) and tips apply
where it has them, the applying model's otherwise.

Stored as the `system` key of the ATS match explanation (`jobs.ats_explanation`): key (the Job's system as detected,
or "unknown"), name (None when it isn't modelled), model (the model that applies), feature, scores, how, scoring,
reads, form_answers, native_label (None when there is none), file_limits {formats, max_mb, source}, tips,
verification (verified | partly_unverified | general_rules), unverified, citations and note.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .checks import GENERAL_LIMITS, FileLimits

GENERAL = "general"


@dataclass(frozen=True)
class SystemModel:
    """The ATS model that applies to one Job's system: `own` is the system's own entry (None when it isn't
    modelled), `applies` the entry (named `model`) whose labels shape the estimate; `limits` are the CV file limits
    of the readability check."""
    key: str
    own: dict | None
    model: str
    applies: dict
    limits: FileLimits

    def explain(self, ats: dict, rough: bool) -> dict:
        """The employer's-system block of an ATS match explanation (`rough`: a rough estimate, made without the AI)."""
        about = self.own or self.applies
        inputs = about.get("inputs") or {}
        return {"key": self.key, "name": (self.own or {}).get("name"), "model": self.model,
                "feature": about.get("feature"), "scores": about.get("scores", "unknown"),
                "how": about.get("how", "unknown"), "scoring": about.get("scoring"), "reads": inputs.get("reads"),
                "form_answers": inputs.get("form_answers"),
                "native_label": None if rough else native_label(self.applies, ats),
                "file_limits": self.limits.to_dict(),
                "tips": list((self.own or {}).get("tips") or self.applies.get("tips") or []),
                "verification": (self.applies.get("verification") or {}).get("status", "general_rules"),
                "unverified": list((about.get("verification") or {}).get("unverified") or []),
                "citations": list(dict.fromkeys(m["citation"] for m in (self.own, self.applies)
                                                if m and m.get("citation"))),
                "note": (self.own or {}).get("note")}


class Models:
    """The ATS models, as loaded from their data file."""

    def __init__(self, data: dict):
        self.models = (data or {}).get("models") or {}

    def for_system(self, system: str | None) -> SystemModel:
        """The model that applies to a Job on `system` (as detected from its URL)."""
        key = (system or "").strip().lower()
        own = self.models.get(key) if key != GENERAL else None
        model = (own or {}).get("estimate_with") or (key if own else GENERAL)
        applies = self.models.get(model) or {}
        limits = self._limits(key if own and own.get("file_limits") else model)  # the system's own, when it has any
        return SystemModel(key=key or "unknown", own=own, model=model, applies=applies, limits=limits)

    def _limits(self, model: str) -> FileLimits:
        """The CV file limits of a model: its own where documented, the general model's otherwise (and its size,
        when the model documents only the formats)."""
        general = (self.models.get(GENERAL) or {}).get("file_limits") or {}
        default = FileLimits(tuple(general.get("formats") or GENERAL_LIMITS.formats),
                             float(general.get("max_mb") or GENERAL_LIMITS.max_mb), GENERAL_LIMITS.source)
        own = (self.models.get(model) or {}).get("file_limits")
        if model == GENERAL or not own:
            return default
        qualifiers = [] if own.get("verified", True) else ["unverified"]
        if own.get("max_mb") is None:
            qualifiers.append(f"size: {default.source}")
        name = self.models[model].get("name") or model
        return FileLimits(tuple(str(f).lower() for f in own.get("formats") or default.formats),
                          float(own["max_mb"]) if own.get("max_mb") is not None else default.max_mb,
                          f"{name} ({'; '.join(qualifiers)})" if qualifiers else name)


def native_label(model: dict, ats: dict) -> str | None:
    """An AI estimate in the model's own words: its first native-label rule that matches, or None when none does. (A
    rough estimate gets no native label: it doesn't read requirements the way these systems do.)"""
    for rule in model.get("native_labels") or []:
        if "tiers" in rule and ats.get("tier") not in rule["tiers"]:
            continue
        if "readability" in rule and _readability(ats) != rule["readability"]:
            continue
        return re.sub(r"\{(percent|tier)\}", lambda m: str(ats.get(m.group(1))), str(rule["label"]))
    return None


def _readability(ats: dict) -> str | None:
    """The CV readability risk the match's checks found (low | some | high | unchecked), if they ran."""
    return ((ats.get("checks") or {}).get("readability") or {}).get("status")


SCORES = {"default": "On unless the employer switches it off", "optional": "Only if the employer turns it on",
          "unknown": "Not known whether it scores candidates"}
FORM_ANSWERS = {True: "; your form answers count too", False: "; your form answers don't count towards it",
                None: "; whether your form answers count isn't documented"}


def headline(system: dict, rough: bool) -> str:
    """The employer's system in one line: which it is, and how this estimate (`rough`: made without the AI) would
    likely show there."""
    name = system["name"]
    known = f"{name} ({system['feature']})" if name and system.get("feature") else name or (
        "not known" if system["key"] == "unknown" else f"{system['key']}, not modelled")
    if system["model"] == GENERAL:
        return f"{known} — general rules apply."
    if system["native_label"]:
        return f"{known} — on {name} this would likely show as {system['native_label']}."
    if rough:
        return f"{known} — without the AI, this estimate isn't put in {name}'s own terms."
    if system["how"] == "ranking":
        return f"{known} — it ranks candidates rather than labelling them, so this estimate has no {name} label."
    return f"{known} — the model has no {name} label for this estimate."


def summary(system: dict, rough: bool) -> str:
    """The headline, and whether the system's model is only partly verified, for the daily report."""
    unverified = " Partly unverified." if system["verification"] == "partly_unverified" else ""
    return headline(system, rough) + unverified


CITED = " § "  # a model's citation (config/ats_models.yaml): "<research note's path> § <its section>"


def cited_section(citation: str) -> str | None:
    """The section of the research note a model's citation names; None when it names none."""
    _, _, section = citation.partition(CITED)
    return section or None


def _verification(system: dict) -> list[str]:
    """How far the model is verified, its sources, what couldn't be verified, and what the native label is not."""
    name, sources = system["name"], "; ".join(system["citations"])
    status = system["verification"]
    if status == "verified":
        said = f"Verified from {name}'s own documentation"
    elif status == "partly_unverified":
        said = "Partly unverified"
    else:
        said = f"General rules, not {name}'s own" if name else "General rules, not specific to this employer's system"
    lines = [f"    {said} (source: {sources})."]
    if system["unverified"]:
        about = f" about {name}" if status == "general_rules" else ""
        lines.append(f"    Unverified{about}: {'; '.join(system['unverified'])}.")
    if system["native_label"]:
        lines.append(f"    The label is gmj's reading of this estimate in {name}'s terms, not {name}'s own score.")
    return lines


def render_system(system: dict | None, rough: bool) -> list[str]:
    """The employer's system as plain-word lines, under the ATS match (`rough`: made without the AI) in `gmj show`."""
    if not system:
        return []
    lines = [f"  Employer's system: {headline(system, rough)}"]
    if system.get("note"):
        lines.append(f"    {system['note']}")
    if system.get("scoring"):
        lines.append(f"    {SCORES.get(system['scores'], SCORES['unknown'])}: {system['scoring']}.")
    if system.get("reads"):
        lines.append(f"    What it reads: {system['reads']}{FORM_ANSWERS.get(system['form_answers'], '')}.")
    if system["tips"]:
        lines += ["    Tips:", *(f"      · {tip}" for tip in system["tips"])]
    return lines + _verification(system)
