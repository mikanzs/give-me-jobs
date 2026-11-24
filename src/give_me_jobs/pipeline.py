"""End-to-end workflow: ingest -> evaluate -> prepare (CV/cover letter) -> apply -> monitor -> report."""
from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path

from . import ats_match, ats_models, checks as ats_checks, freshness
from .apply import engine
from .apply.fields import Context
from .cover_letter import generate as gen_cover, needed as cover_needed
from .cv import ats as cv_ats
from .cv.guard import check_text
from .cv.parse import parse as parse_cv
from .cv.tailor import build as build_cv, content as tailored_content
from .db import Tracker
from .filters import eligibility, injection, role
from .llm import LLM
from .models import Job
from .monitor import email_monitor, liveness
from .explanation import build_fit
from .profile import Profile, Taxonomy, required_years
from .scoring import fit_preferences, heuristic, llm_score
from .textutil import add_business_days, days_old, fold, today

log = logging.getLogger("gmj")
TAILORED_UNREAD = ("Your scores were worked out again since your Tailored CV was matched, and it can't be read again: "
                   "`gmj cv tailor {uid}` makes an up-to-date one.")


class App:
    """Holds the loaded settings, tracker, LLM and profile for one run."""

    def __init__(self, settings):
        self.s = settings
        self.tracker = Tracker(settings.data_dir / "tracker.db")
        self.llm = LLM(settings)
        self.tax = Taxonomy(settings.keywords)
        self.profile = Profile(settings.profile, self.tax)
        self.fit_prefs = fit_preferences(settings)
        self.ats_models = ats_models.Models(settings.ats_models)
        self.inputs = freshness.current(settings, self.fit_prefs)  # what scores worked out now are worked out from
        self.approved_path = settings.data_dir / "approved_answers.json"
        self._parsed: dict = {}  # CV parsing checks per (file, version), for the readability check

    # ------------------------------------------------------------------ ingest
    def ingest(self, jobs: list[Job]) -> dict:
        stats = {"new": 0, "known": 0, "duplicate": 0}
        new_uids = []
        for j in jobs:
            if not j.title or not j.company:
                continue
            uid, outcome = self.tracker.upsert_job(j)
            stats[outcome] += 1
            if outcome == "new":
                new_uids.append(uid)
        stats["new_uids"] = new_uids
        return stats

    # ---------------------------------------------------------------- evaluate
    def evaluate(self, uids: list[str] | None = None, force: bool = False, age_filter: bool = True) -> dict:
        """Scores new Jobs (or, with `force`, the Jobs given), storing each explanation with the inputs it was worked
        out from. A Job past applying keeps its scores; one already further on than qualified stays there while it
        still qualifies, and keeps its tailoring. `age_filter=False` keeps a tracked Job from being dropped for the
        age of its posting."""
        out = {"evaluated": 0, "qualified": [], "review": [], "filtered": 0, "low_fit": 0}
        refusal = self._onboarding_refusal()
        if refusal:  # scoring against an empty Fact bank is meaningless: the jobs wait in `new`
            return {**out, **refusal}
        rows = [self.tracker.job(u) for u in uids] if uids else self.tracker.jobs(stage="new")
        max_age = int(self.s.get("search.max_age_days", 14))
        apply_t, review_t = int(self.s.get("scoring.apply_threshold", 75)), int(self.s.get("scoring.review_threshold", 65))
        for j in rows:
            if j is None or (j["stage"] != "new" and not force) or j["stage"] in freshness.PAST_APPLYING:
                continue
            out["evaluated"] += 1
            uid, notes, before = j["uid"], [], ats_match.ats_of(j)
            age = days_old(j["published_at"])
            if age_filter and age is not None and age > max_age:
                self.tracker.update_job(uid, stage="filtered_out", notes=f"stale: published {age} days ago")
                out["filtered"] += 1
                continue
            tier, why = role.classify_title(j["title"])
            if tier in ("excluded", "none"):
                self.tracker.update_job(uid, stage="filtered_out", role_tier=tier, notes=why)
                out["filtered"] += 1
                continue
            el = eligibility.check(j["location"], j["workplace"], j["description"])
            if el.status == "INELIGIBLE":
                self.tracker.update_job(uid, stage="filtered_out", role_tier=tier, eligibility=el.status,
                                        eligibility_evidence=el.summary)
                out["filtered"] += 1
                continue
            hits = injection.scan(j["description"])
            if hits:
                self.tracker.add_flag(uid, "prompt-injection")
                notes.append(f"posting contains AI-directed instructions (ignored): {hits[0][:90]}")
            fit = heuristic(j["title"], j["description"], tier, self.profile, self.tax, self.fit_prefs)
            past_prefilter = fit.total >= int(self.s.get("scoring.heuristic_prefilter", 45))
            if self.llm.available and self.s.get("scoring.llm_rescore", True) and past_prefilter:
                try:
                    lf = llm_score(self.llm, self.profile, j["company"], j["title"], j["location"], j["description"],
                                   self.fit_prefs)
                    if el.status in ("LIKELY", "UNCLEAR") and lf.eligibility_verdict == "yes" and lf.eligibility_quote:
                        el.status, el.evidence = "ELIGIBLE", [f"quoted from posting: \"{lf.eligibility_quote[:160]}\""]
                    elif lf.eligibility_verdict == "no" and el.status != "ELIGIBLE":
                        el.status, el.evidence = "INELIGIBLE", el.evidence + ["LLM: relocation/office or country restriction"]
                    fit = lf
                except Exception as e:
                    notes.append(f"AI scoring failed, rules-based score kept ({type(e).__name__})")
            if el.status == "INELIGIBLE":
                stage = "filtered_out"
            elif fit.total < review_t:
                stage = "low_fit"
            elif fit.total >= apply_t and el.status == "ELIGIBLE" and not hits and not fit.unmet_mandatory:
                stage = "qualified"
            else:
                stage = "review"
                if el.status != "ELIGIBLE":
                    notes.append(f"eligibility {el.status}: verify Brazil hiring before applying")
                if fit.unmet_mandatory:
                    notes.append("unmet mandatory: " + "; ".join(fit.unmet_mandatory[:3]))
            if stage == "qualified" and j["stage"] in freshness.PAST_QUALIFIED:  # it stays as far as it got
                stage, notes = j["stage"], [j["notes"]] if j["notes"] else []
            ats = self.ats_match(j) if past_prefilter and el.status != "INELIGIBLE" else None
            if ats:
                self._shape(j, ats, el)
            self.tracker.update_job(uid, stage=stage, role_tier=tier, eligibility=el.status, eligibility_evidence=el.summary,
                                    fit_score=fit.total, fit_breakdown=fit.parts, fit_method=fit.method,
                                    fit_explanation={**build_fit(fit, apply_t, review_t),
                                                     "inputs": freshness.recorded(self.inputs, freshness.FIT_INPUTS)},
                                    ats_explanation=ats,
                                    fit_reasons=json.dumps({"reasons": fit.reasons, "risks": fit.risks,
                                                            "unmet_mandatory": fit.unmet_mandatory,
                                                            "cover_letter_recommended": fit.cover_letter_recommended}, ensure_ascii=False),
                                    notes=" | ".join(notes))
            self.tracker.event(uid, "evaluated", f"{stage} score={fit.total} ({fit.method}) eligibility={el.status}")
            if ats and before and before.get("tailoring"):
                self._keep_tailoring(uid, before["tailoring"])
            if stage == "qualified":
                out["qualified"].append(uid)
            elif stage == "review":
                out["review"].append(uid)
            elif stage == "low_fit":
                out["low_fit"] += 1
            else:
                out["filtered"] += 1
        self.tracker.commit()
        return out

    def _keep_tailoring(self, uid: str, tailoring: dict) -> None:
        """A Job's tailoring, once its ATS match has been worked out again: the decision and the "before" value
        follow the new match, and the Tailored CV it was matched on is read again for the "after" value (or, when
        that CV's content can't be read again, the explanation says so)."""
        self.assess_cv(uid)
        if not tailoring.get("cv"):
            return
        j = self.tracker.job(uid)
        cv = tailored_content(j["cv_version"]) if Path(j["cv_version"] or "").name == tailoring["cv"] else None
        if cv is not None:
            self._match_tailored(uid, cv, tailoring["cv"])
            return
        match = ats_match.ats_of(j)
        match["tailoring"].update(cv=tailoring["cv"], note=TAILORED_UNREAD.format(uid=uid[:8]))
        self.tracker.update_job(uid, ats_explanation=match)

    def rescore(self, uids: list[str] | None = None, force: bool = False) -> dict:
        """Works the scores out again for the Jobs whose inputs changed since they were scored (`stale`), or for
        the Jobs given with `force`. Jobs past applying (applied, closed) keep theirs. A changed Fact bank or
        Preferences redo the Fit score, the ATS ratings and the checks (a posting's requirement analysis is reused
        while its text is unchanged); changed Application answers redo only the checks, the one part reading them."""
        out = {"rescored": [], "rechecked": []}
        refusal = self._onboarding_refusal()
        if refusal:
            return {**out, **refusal}
        rows = [self.tracker.job(u) for u in uids] if uids else self.tracker.jobs(stage=list(freshness.RESCORED))
        for j in rows:
            if j is None or j["stage"] not in freshness.RESCORED:
                continue
            changed = set(self.stale(j))
            if force or changed & {"fact_bank", "preferences"}:
                self.evaluate([j["uid"]], force=True, age_filter=False)
                out["rescored"].append(j["uid"])
            elif changed:
                match = self._shape(j, ats_match.ats_of(j))  # the checks, and the system's label that reads them
                self.tracker.update_job(j["uid"], ats_explanation=match)
                out["rechecked"].append(j["uid"])
        self.tracker.commit()
        return out

    def ats_match(self, j) -> dict | None:
        """The ATS match for a tracked Job: the posting's requirements, rated against the Fact bank. The AI reads
        the requirements once per posting text; the ratings are redone each time. Without an AI, or when it can't
        read the posting, the rough estimate stands in and says why."""
        if not self.llm.available:
            return ats_match.rough(j["description"], self.profile, self.tax)
        posting = ats_match.posting_hash(j["description"])
        try:
            requirements = self.tracker.requirement_analysis(posting)
            if requirements is None:
                requirements = ats_match.extract_requirements(self.llm, j["title"], j["description"], self.tax)
                if requirements:
                    self.tracker.save_requirement_analysis(posting, requirements)
            if not requirements:
                return ats_match.rough(j["description"], self.profile, self.tax,
                                       ["The AI found no requirements it could quote from the posting."])
            return ats_match.explain(ats_match.rate(self.llm, requirements, self.profile), "ai", j["description"])
        except Exception as e:
            return ats_match.rough(j["description"], self.profile, self.tax,
                                   [f"The AI couldn't read the posting's requirements ({type(e).__name__})."])

    def _shape(self, j, ats: dict, el: eligibility.Eligibility | None = None) -> dict:
        """What the employer's system adds to a Job's ATS match, through its ATS model: the separate checks (the CV
        read against the system's file limits), then the system's own label, tips and verification status; and the
        inputs the match is now worked out from. Every path that works the checks out (again) goes through here."""
        model = self.ats_models.for_system(j["ats"])
        ats["checks"] = self.checks(j, el, model.limits)
        ats["system"] = model.explain(ats)
        ats["inputs"] = freshness.recorded(self.inputs, freshness.ATS_INPUTS)
        return ats

    def checks(self, j, el: eligibility.Eligibility | None = None,
               limits: ats_checks.FileLimits | None = None) -> dict:
        """The separate checks shown next to a Job's ATS match (see checks.py); they never change its percent.
        `el` is the Job's Eligibility (default: as stored with it); `limits` the CV file limits (default: those of
        the ATS model for the Job's system)."""
        limits = limits or self.ats_models.for_system(j["ats"]).limits
        if el is None:
            status = j["eligibility"] or "UNCLEAR"
            evidence = (j["eligibility_evidence"] or "").removeprefix(f"{status}: ")
            el = eligibility.Eligibility(status, [evidence] if evidence else [])
        years = self.profile.years_pm if self.profile.data.get("pm_start") else None
        roles = [r for exp in self.profile.data.get("experience", []) for r in exp.get("roles", [])]
        cv = self.s.path("master_cv")
        return {"knockout": ats_checks.knockout(j["description"], self.s.answers, el, years),
                "title": ats_checks.title_seniority(j["title"], required_years(j["description"]), roles, years),
                "readability": ats_checks.readability(cv, self._parsing(cv), limits)}

    def stale(self, j) -> list[str]:
        """The inputs (fact_bank, answers, preferences) that changed since the Job's scores were worked out."""
        return freshness.changed(j, self.inputs)

    def _parsing(self, cv: Path) -> list:
        """The CV parsing checks for a CV file, read once per version of the file."""
        if not cv.exists():
            return []
        key = (str(cv), cv.stat().st_mtime_ns, cv.stat().st_size)
        if key not in self._parsed:
            self._parsed[key] = cv_ats.parsing_checks(parse_cv(cv), self.profile)
        return self._parsed[key]

    # ----------------------------------------------------------------- prepare
    def assess_cv(self, uid: str, cv_path: Path | None = None) -> cv_ats.CVAssessment:
        """The tailoring decision for the master CV (or another CV file, then not stored), taken from the Job's ATS
        match: the stored one, or one worked out now. The match records the decision and its "before" value."""
        j = self.tracker.job(uid)
        match = ats_match.ats_of(j)
        if match is None:
            match = self.ats_match(j)
            if match:
                self._shape(j, match)  # with the Eligibility stored with the Job
            self.tracker.update_job(j["uid"], ats_explanation=match)
        unmet = json.loads(j["fit_reasons"] or "{}").get("unmet_mandatory", []) if j["fit_reasons"] else []
        a = cv_ats.assess(cv_path or self.s.path("master_cv"), j["description"], j["title"], j["ats"], self.profile,
                          self.tax, unmet_mandatory=unmet, cv_language=self.s.get("cv.language", "en"), match=match,
                          limits=self.ats_models.for_system(j["ats"]).limits)
        if cv_path is None:
            if match is not None:
                match["tailoring"] = {"decision": a.decision, "reasons": a.reasons, "surface": a.surface,
                                      "before": match["percent"], "after": None, "tailored": None, "cv": None,
                                      "note": None}
            self.tracker.update_job(j["uid"], cv_assessment=a.decision, cv_report=a.to_dict(), ats_explanation=match)
        return a

    def _match_tailored(self, uid: str, cv: dict, cv_name: str) -> None:
        """The ATS match worked out again on a Tailored CV, the way the master CV's was (the AI reads the Tailored
        CV against the same requirements, or the rough estimate counts the terms it names), stored as the "after"
        value next to the "before"."""
        j = self.tracker.job(uid)
        match = ats_match.ats_of(j)
        if not match or "tailoring" not in match:
            return
        tailored, note = None, None
        if match["method"] == "rough":
            tailored = ats_match.rough(j["description"], self.profile, self.tax, cv=cv)
        elif not self.llm.available:
            note = "The AI isn't available to read the Tailored CV, so there is no \"after\" value yet."
        else:
            requirements = self.tracker.requirement_analysis(match["posting_hash"]) or [
                {k: r[k] for k in ("kind", "skill", "quote")} for r in match["requirements"]]
            try:
                tailored = ats_match.explain(ats_match.rate(self.llm, requirements, self.profile, cv=cv), "ai",
                                             j["description"])
            except Exception as e:
                note = f"The AI couldn't read the Tailored CV ({type(e).__name__}), so there is no \"after\" value yet."
        match["tailoring"].update(cv=cv_name, after=tailored["percent"] if tailored else None, note=note,
                                  tailored={k: tailored[k] for k in ats_match.TAILORED} if tailored else None)
        self.tracker.update_job(uid, ats_explanation=match)

    def _onboarding_refusal(self) -> dict | None:
        """Scores, materials and applications need the Candidate's own Fact bank; jobs are left untouched until then."""
        why = self.s.onboarding_needed
        return {"status": "onboarding_needed", "detail": why} if why else None

    def prepare(self, uid: str, check_live: bool = True, form_requires_cover: bool = False) -> dict:
        refusal = self._onboarding_refusal()
        if refusal:
            return refusal
        j = self.tracker.job(uid)
        if check_live and self.s.get("monitor.liveness_check", True):
            ok, why = liveness.check(j)
            self.tracker.update_job(j["uid"], is_active=int(ok))
            if not ok:
                self.tracker.update_job(j["uid"], stage="closed", notes=f"closed before applying: {why}")
                return {"status": "closed", "detail": why}
        a = self.assess_cv(j["uid"])
        if a.decision == cv_ats.MANUAL:
            self.tracker.update_job(j["uid"], stage="blocked", notes="CV manual review: " + "; ".join(a.reasons))
            return {"status": "manual_review", "detail": a.reasons}
        cv_path, changes, tailored = build_cv(self.s, self.llm, self.profile, self.tax, self.tracker.job(j["uid"]), a)
        if tailored is not None:
            self._match_tailored(j["uid"], tailored, Path(cv_path).name)
        fr = json.loads(j["fit_reasons"] or "{}") if j["fit_reasons"] else {}
        need, why = cover_needed(j["fit_score"], form_requires_cover, fr.get("cover_letter_recommended", False),
                                 int(self.s.get("cover_letter.auto_when_fit_at_least", 85)))
        cover = None
        if need:
            try:
                cover, _ = gen_cover(self.s, self.llm, self.profile, self.tax, self.tracker.job(j["uid"]))
            except Exception as e:
                if form_requires_cover:
                    self.tracker.update_job(j["uid"], stage="blocked", notes=f"cover letter required: {e}")
                    return {"status": "blocked", "detail": str(e)}
                why += f" — skipped: {e}"
        self.tracker.update_job(j["uid"], cv_version=str(cv_path), cover_letter=str(cover) if cover else "")
        self.tracker.event(j["uid"], "prepared", f"cv={Path(cv_path).name} ({a.decision}); cover={'yes' if cover else 'no'} ({why})")
        self.tracker.commit()
        return {"status": "prepared", "cv": str(cv_path), "cover": str(cover) if cover else None,
                "decision": a.decision, "changes": changes, "cover_reason": why}

    # ------------------------------------------------------------------- apply
    def _approved(self, uid: str) -> dict:
        approved = {fold(k): v for k, v in (self.s.answers.get("approved_answers") or {}).items()}
        if self.approved_path.exists():
            approved.update({fold(k): v for k, v in json.loads(self.approved_path.read_text(encoding="utf-8")).items()})
        approved.update({fold(k): v for k, v in self.tracker.answered(uid).items()})
        return approved

    def _drafter(self, job):
        if not (self.llm.available and self.s.get("apply.allow_llm_free_text", True)):
            return None

        def draft(question: str) -> str | None:
            if question == "__cover_letter_text__":
                import docx
                return "\n\n".join(p.text for p in docx.Document(job["cover_letter"]).paragraphs if p.text.strip())
            txt = self.llm.complete(
                "Answer a job-application question for the candidate in first person, max 120 words, plain and specific. "
                "Use ONLY facts from the profile; if the profile cannot answer it truthfully reply exactly: UNKNOWN.",
                f"<candidate_profile>\n{self.profile.condensed()}\n</candidate_profile>\n<job_posting>\n{job['company']} — "
                f"{job['title']}\n{job['description'][:6000]}\n</job_posting>\nQuestion: {question}").strip()
            if not txt or "UNKNOWN" in txt[:20]:
                return None
            if check_text(txt, self.profile.text, self.profile, self.tax, job["description"], set(job["company"].split())):
                return None
            self.tracker.event(job["uid"], "llm_answer", json.dumps({"q": question, "a": txt}, ensure_ascii=False))
            return txt
        return draft

    def apply_queue(self, mode: str) -> list:
        """Qualified jobs, plus jobs a previous dry run prepared once you switch to assisted/auto."""
        rows = list(self.tracker.jobs(stage="qualified"))
        if mode != "dry_run":
            rows += [r for r in self.tracker.jobs(stage="prepared")
                     if (r["notes"] or "").startswith(("form filled, not submitted (dry run)", "materials ready"))]
        return rows

    def can_apply(self, j, mode: str) -> str | None:
        apply_t = int(self.s.get("scoring.apply_threshold", 75))
        if self.tracker.already_applied(j["uid"]):
            return "already applied (or duplicate of an application)"
        if j["eligibility"] != "ELIGIBLE":
            return f"eligibility is {j['eligibility']}"
        if (j["fit_score"] or 0) < apply_t:
            return f"fit score {j['fit_score']} < {apply_t}"
        if not j["is_active"]:
            return "posting closed"
        if "prompt-injection" in (j["flags"] or ""):
            return "posting contains AI-directed instructions — apply manually"
        if j["cv_assessment"] == cv_ats.MANUAL:
            return "CV needs manual review"
        if mode == "auto" and self.tracker.applications_today() >= int(self.s.get("apply.max_per_day", 5)):
            return "daily application cap reached"
        return None

    def apply(self, uid: str, mode: str | None = None, headless: bool | None = None) -> dict:
        refusal = self._onboarding_refusal()
        if refusal:
            return refusal
        mode = mode or self.s.get("apply.mode", "dry_run")
        j = self.tracker.job(uid)
        reason = self.can_apply(j, mode)
        if reason:
            return {"status": "skipped", "detail": reason}
        if not j["cv_version"]:
            prep = self.prepare(j["uid"])
            if prep["status"] != "prepared":
                return prep
            j = self.tracker.job(j["uid"])
        ctx = Context(answers=self.s.answers, contact=self.profile.data["contact"], years_pm=self.profile.years_pm,
                      cv_path=j["cv_version"], cover_path=j["cover_letter"] or None, source=j["source"],
                      approved=self._approved(j["uid"]), free_text=self._drafter(j))
        res = engine.apply_to_job(j, ctx, mode, self.s, headless=self.s.get("apply.headless", True) if headless is None else headless)
        if res.status == "blocked" and any("cover letter required" in b["reason"] for b in res.blocks) and not j["cover_letter"]:
            prep = self.prepare(j["uid"], check_live=False, form_requires_cover=True)
            if prep.get("cover"):
                return self.apply(j["uid"], mode, headless)
        engine.log_result(self.tracker, j, res)
        self._record(j, res, mode)
        return {"status": res.status, "detail": res.detail, "blocks": res.blocks, "screenshots": res.screenshots}

    def _record(self, j, res, mode: str) -> None:
        uid = j["uid"]
        cv_name = Path(j["cv_version"]).name if j["cv_version"] else ""
        cover_name = Path(j["cover_letter"]).name if j["cover_letter"] else "No"
        fu = add_business_days(date.today(), int(self.s.get("monitor.follow_up_business_days", 10))).isoformat()
        if res.status == "submitted":
            self.tracker.record_application(uid, application_url=j["apply_url"], cv_version=cv_name, cover_letter=cover_name,
                                            application_date=today(), submission_status="Submitted", current_status="Applied",
                                            employer_app_id=res.employer_app_id, follow_up_date=fu,
                                            confirmation_evidence=res.confirmation, mode=mode)
            self.tracker.update_job(uid, stage="applied")
        elif res.status == "pending_verification":
            self.tracker.record_application(uid, application_url=j["apply_url"], cv_version=cv_name, cover_letter=cover_name,
                                            application_date=today(), submission_status="Pending", current_status="Unconfirmed",
                                            follow_up_date=fu, mode=mode, notes=res.detail)
            self.tracker.update_job(uid, stage="applied")
        elif res.status == "failed":
            self.tracker.record_application(uid, application_url=j["apply_url"], cv_version=cv_name, cover_letter=cover_name,
                                            submission_status="Failed", mode=mode, notes=res.detail)
        elif res.status == "blocked":
            for b in res.blocks:
                self.tracker.add_question(uid, b["question"], b.get("field_type", ""), b.get("options"), b["reason"])
            self.tracker.update_job(uid, stage="blocked", notes=res.detail)
        elif res.status == "prepared":
            self.tracker.update_job(uid, stage="prepared", notes=res.detail)
        elif res.status == "manual":
            self.tracker.update_job(uid, stage="manual", notes=res.detail)
        self.tracker.commit()

    # ----------------------------------------------------------------- monitor
    def monitor(self) -> dict:
        out = {"email": email_monitor.run(self.s, self.tracker, self.llm)}
        leads = out["email"].get("leads") or []
        if leads:  # LinkedIn pages sit behind a login: keep them as leads for `gmj add <url> --jd-file`
            f = self.s.data_dir / "linkedin_leads.csv"
            known = set(f.read_text(encoding="utf-8").split()) if f.exists() else set()
            with open(f, "a", encoding="utf-8") as fh:
                for url in leads:
                    if not any(url in k for k in known):
                        fh.write(f"{today()},{url}\n")
        if self.s.get("monitor.liveness_check", True):
            tracked = self.tracker.jobs(stage=["qualified", "review", "prepared", "blocked"])
            out["closed"] = liveness.refresh(self.tracker, tracked)
        self.tracker.commit()
        return out
