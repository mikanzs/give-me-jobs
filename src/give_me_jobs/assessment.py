"""The ATS match side of a Job: its ATS match of the master CV, the separate checks and the employer's system that go
with it, the tailoring decision taken from that match, and the match again on a Tailored CV ("after").

The `App` delegates to an `Assessment`; the AI in use is passed in on each call that may ask it, as a Run can switch
it off half-way (see llm.py). Stored as the Job's `ats_explanation` (see ats_match.py)."""
from __future__ import annotations

from pathlib import Path

from . import ats_match, ats_models, checks, freshness
from .cv import ats as cv_ats, tailor
from .cv.parse import parse as parse_cv
from .filters import eligibility
from .profile import required_years

TAILORED_UNREAD = ("Your scores were worked out again since your Tailored CV was matched, and it can't be read again: "
                   "`gmj cv tailor {uid}` makes an up-to-date one.")
NO_MASTER_CV = ("No master CV file was found ({name}), so this reads your Fact bank laid out as a CV; the employer's "
                "system reads the CV file you send.")
NO_REQUIREMENTS = "The AI found no requirements it could quote from the posting."
NO_AI_FOR_TAILORED = "The AI isn't available to read the Tailored CV, so there is no \"after\" value yet."


class Assessment:
    """The ATS matches, checks and tailoring decisions of one Run."""

    def __init__(self, settings, tracker, profile, tax, inputs: dict[str, str]):
        self.s, self.tracker, self.profile, self.tax = settings, tracker, profile, tax
        self.models = ats_models.Models(settings.ats_models)
        self.inputs = inputs  # the inputs' fingerprints now (see freshness.py)
        self._parsed: dict = {}  # each CV file as parsed, and the master CV's content, per (file, version)

    # ------------------------------------------------------------ the ATS match of the master CV
    def match(self, llm, j) -> dict | None:
        """The ATS match of the master CV for a tracked Job: the posting's requirements, rated on what the master CV
        shows. The AI reads the requirements once per posting text (an empty reading is kept too); the ratings are
        redone each time. Without an AI, or when it can't read the posting, the rough estimate stands in and says
        why."""
        cv, notes = self.master_cv()
        posting = j["description"]
        if not llm.available:
            return ats_match.rough(posting, self.profile, self.tax, cv, notes)
        key = ats_match.posting_hash(posting)
        try:
            requirements = self.tracker.requirement_analysis(key)
            if requirements is None:
                requirements = ats_match.extract_requirements(llm, j["title"], posting, self.tax)
                self.tracker.save_requirement_analysis(key, requirements)
            if not requirements:
                return ats_match.rough(posting, self.profile, self.tax, cv, [*notes, NO_REQUIREMENTS])
            return ats_match.explain(ats_match.rate(llm, requirements, cv, self.profile), "ai", posting, notes)
        except Exception as e:
            return ats_match.rough(posting, self.profile, self.tax, cv,
                                   [*notes, f"The AI couldn't read the posting's requirements ({type(e).__name__})."])

    def master_cv(self) -> tuple[dict, list[str]]:
        """The master CV's content as the ATS match reads it (what the file's own text shows of the Fact bank), and
        a note when there is no master CV file to read."""
        path = self.s.path("master_cv")
        if not path.exists():
            return tailor.master(self.profile, None), [NO_MASTER_CV.format(name=path.name)]
        key = ("master", *self._version(path))
        if key not in self._parsed:
            self._parsed[key] = tailor.master(self.profile, self._parsed_doc(path).text)
        return self._parsed[key], []

    def with_checks(self, j, ats: dict, el: eligibility.Eligibility | None = None,
                    ats_reading: str | None = freshness.ATS_READING) -> dict:
        """What the employer's system adds to a Job's ATS match, through its ATS model: the separate checks (the CV
        read against the system's file limits), then the system's own label, tips and verification status; and the
        inputs the match is now worked out from, `ats_reading` being the version of how its ratings were read: now's,
        unless they weren't read again (see `recheck`). Every path that works the checks out (again) goes through
        here."""
        model = self.models.for_system(j["ats"])
        ats["checks"] = self.checks_for(j, el, model.limits)
        ats["system"] = model.explain(ats, ats_match.is_rough(ats))
        ats["inputs"] = freshness.recorded({**self.inputs, freshness.ATS_READING_INPUT: ats_reading},
                                           freshness.ATS_INPUTS)
        return ats

    def recheck(self, j) -> dict:
        """A Job's stored ATS match with its checks worked out again: all that changed Application answers change.
        Its ratings aren't read again, so it keeps the version they were read with."""
        ats = ats_match.ats_of(j)
        return self.with_checks(j, ats, ats_reading=(ats.get("inputs") or {}).get(freshness.ATS_READING_INPUT))

    def checks_for(self, j, el: eligibility.Eligibility | None = None, limits: checks.FileLimits | None = None) -> dict:
        """The separate checks shown next to a Job's ATS match (see checks.py); they never change its percent.
        `el` is the Job's Eligibility (default: as stored with it); `limits` the CV file limits (default: those of
        the ATS model for the Job's system)."""
        limits = limits or self.models.for_system(j["ats"]).limits
        if el is None:
            status = j["eligibility"] or "UNCLEAR"
            evidence = (j["eligibility_evidence"] or "").removeprefix(f"{status}: ")
            el = eligibility.Eligibility(status, [evidence] if evidence else [])
        cv = self.s.path("master_cv")
        years = self.profile.years_in_product
        return {"knockout": checks.knockout(j["description"], self.s.answers, el),
                "title": checks.title_seniority(j["title"], required_years(j["description"]), self.profile.roles,
                                                years),
                "readability": checks.readability(cv, self.parsing(cv), limits)}

    @staticmethod
    def _version(cv: Path) -> tuple:
        return str(cv), cv.stat().st_mtime_ns, cv.stat().st_size

    def _parsed_doc(self, cv: Path):
        """A CV file as parsed, read once per version of the file."""
        key = self._version(cv)
        if key not in self._parsed:
            self._parsed[key] = parse_cv(cv)
        return self._parsed[key]

    def parsing(self, cv: Path) -> list:
        """The CV parsing checks of a CV file (none when there is no file)."""
        return cv_ats.parsing_checks(self._parsed_doc(cv), self.profile) if cv.exists() else []

    # ------------------------------------------------------------ the tailoring decision, before and after
    def _past_filters(self, j) -> bool:
        """Whether a Job passed Eligibility and the rules-based pre-filter, so its ATS match is kept with it."""
        return (j["fit_score"] is not None and j["fit_score"] >= self.s.thresholds.prefilter
                and j["eligibility"] not in (None, "INELIGIBLE"))

    def assess_cv(self, llm, uid: str, cv_path: Path | None = None) -> tuple[cv_ats.CVAssessment, dict | None]:
        """The tailoring decision for the master CV (or another CV file, then not stored), taken from the Job's ATS
        match: the stored one, or one worked out now. The match records the decision and its "before" value. A match
        worked out now is kept with the Job only when the Job passed Eligibility and the pre-filter (the AI is spent
        where it matters); the decision then isn't kept either. Returns the decision and the match."""
        j = self.tracker.job(uid)
        match = ats_match.ats_of(j)
        keep = match is not None or self._past_filters(j)
        if match is None:
            match = self.match(llm, j)
            if match:
                self.with_checks(j, match)  # with the Eligibility stored with the Job
            if keep:
                self.tracker.update_job(j["uid"], ats_explanation=match)
        model = self.models.for_system(j["ats"])
        a = cv_ats.assess(cv_path or self.s.path("master_cv"), j["description"], j["ats"], self.profile, self.tax,
                          match, cv_language=self.s.get("cv.language", "en"), limits=model.limits)
        if cv_path is None and keep:
            if match is not None:
                match["tailoring"] = {"decision": a.decision, "reasons": a.reasons, "surface": a.surface,
                                      "before": match["percent"], "after": None, "tailored": None, "cv": None,
                                      "note": None}
            self.tracker.update_job(j["uid"], cv_assessment=a.decision, cv_report=a.to_dict(), ats_explanation=match)
        return a, match

    def match_tailored(self, llm, uid: str, cv: dict, cv_name: str) -> None:
        """The ATS match worked out again on a Tailored CV, the way the master CV's was (the AI reads the Tailored
        CV against the same requirements, or the rough estimate counts the terms it names), stored as the "after"
        value next to the "before"."""
        j = self.tracker.job(uid)
        match = ats_match.ats_of(j)
        if not match or "tailoring" not in match:
            return
        tailored, note = None, None
        if ats_match.is_rough(match):
            tailored = ats_match.rough(j["description"], self.profile, self.tax, cv)
        elif not llm.available:
            note = NO_AI_FOR_TAILORED
        else:
            requirements = self.tracker.requirement_analysis(match["posting_hash"]) or [
                {k: r[k] for k in ("kind", "skill", "quote")} for r in match["requirements"]]
            try:
                tailored = ats_match.explain(ats_match.rate(llm, requirements, cv, self.profile), "ai",
                                             j["description"])
            except Exception as e:
                note = f"The AI couldn't read the Tailored CV ({type(e).__name__}), so there is no \"after\" value yet."
        match["tailoring"].update(cv=cv_name, after=tailored["percent"] if tailored else None, note=note,
                                  tailored={k: tailored[k] for k in ats_match.TAILORED} if tailored else None)
        self.tracker.update_job(uid, ats_explanation=match)

    def keep_tailoring(self, llm, uid: str, tailoring: dict) -> None:
        """A Job's tailoring, once its ATS match has been worked out again: the decision and the "before" value
        follow the new match, and the Tailored CV it was matched on is read again for the "after" value (or, when
        that CV's content can't be read again, the explanation says so)."""
        self.assess_cv(llm, uid)
        if not tailoring.get("cv"):
            return
        j = self.tracker.job(uid)
        cv = tailor.content(j["cv_version"]) if Path(j["cv_version"] or "").name == tailoring["cv"] else None
        if cv is not None:
            self.match_tailored(llm, uid, cv, tailoring["cv"])
            return
        match = ats_match.ats_of(j)
        match["tailoring"].update(cv=tailoring["cv"], note=TAILORED_UNREAD.format(uid=uid[:8]))
        self.tracker.update_job(uid, ats_explanation=match)
