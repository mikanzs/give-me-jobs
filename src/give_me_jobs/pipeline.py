"""End-to-end workflow: ingest -> evaluate -> prepare (CV/cover letter) -> apply -> monitor -> report."""
from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path

from . import answers, ats_match, cover_letter, freshness, records, wording
from .actions import EXPIRED, Actions, placement
from .apply import engine
from .apply.fields import Context
from .cover_letter import generate as gen_cover, needed as cover_needed
from .assessment import Assessment
from .cv import ats as cv_ats
from .cv.guard import check_text
from .cv.tailor import build as build_cv
from .db import Tracker
from .filters import eligibility, injection, role
from .llm import LLM
from .models import Job
from .monitor import email_monitor, liveness
from .explanation import build_fit
from .profile import Profile, Taxonomy
from .scoring import fit_preferences, heuristic, llm_score
from .textutil import add_business_days, days_old, fold, today

log = logging.getLogger("gmj")

LETTER_WAITS = "materials ready, not sent: the Cover letter is a draft waiting for your approval"


def _brought_back(events) -> bool:
    """Whether the Candidate put a Job back after a Run closed it as Expired (board-moves 06)."""
    expired_at = max((i for i, e in enumerate(events)
                      if e["kind"] == "closed" and (e["detail"] or "").startswith(EXPIRED)), default=None)
    return expired_at is not None and any(e["kind"] == "put_back" for e in events[expired_at + 1:])


class App:
    """Holds the loaded settings, tracker, LLM and profile for one run."""

    def __init__(self, settings):
        self.s = settings
        self.tracker = Tracker(settings.data_dir / "tracker.db")
        self.llm = LLM(settings)
        self.tax = Taxonomy(settings.keywords)
        self.profile = Profile(settings.profile, self.tax)
        self.fit_prefs = fit_preferences(settings)
        self.inputs = freshness.current(settings, self.fit_prefs)  # what scores worked out now are worked out from
        self.assessment = Assessment(settings, self.tracker, self.profile, self.tax, self.inputs)
        self.actions = Actions(settings, self.tracker)  # the Candidate's own updates
        self.letters = cover_letter.Letters(self.tracker, self._write_letter)  # Cover letter approval

    # ------------------------------------------------------------------ ingest
    def ingest(self, jobs: list[Job], run: int | None = None) -> dict:
        """Tracks the Jobs given; those new to the tracker record `run` as the Run that first found them."""
        stats = {"new": 0, "known": 0, "duplicate": 0}
        new_uids = []
        for j in jobs:
            if not j.title or not j.company:
                continue
            uid, outcome = self.tracker.upsert_job(j, run)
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
        max_age = self.s.max_age_days
        thresholds = self.s.thresholds
        for j in rows:
            if j is None or (j["stage"] != "new" and not force) or j["stage"] in freshness.PAST_APPLYING:
                continue
            out["evaluated"] += 1
            uid, notes, before = j["uid"], [], ats_match.ats_of(j)
            age = days_old(j["published_at"])
            if age_filter and age is not None and age > max_age:
                self.tracker.update_job(uid, stage="filtered_out", notes=records.STALE.write(days=age))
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
            past_prefilter = fit.total >= thresholds.prefilter
            if self.llm.available and self.s.get("scoring.llm_rescore", True) and past_prefilter:
                try:
                    lf = llm_score(self.llm, self.profile, j["company"], j["title"], j["location"], j["description"],
                                   self.fit_prefs)
                    if el.status in ("LIKELY", "UNCLEAR") and lf.eligibility_verdict == "yes" and lf.eligibility_quote:
                        el.status, el.evidence = "ELIGIBLE", [eligibility.ai_quoted(lf.eligibility_quote)]
                    elif lf.eligibility_verdict == "no" and (el.status != "ELIGIBLE" or el.location_field_only):
                        # an ELIGIBLE on a generic location field alone ("Anywhere in the World") is no stronger
                        # than a LIKELY: some boards write it whatever the posting says
                        el.status, el.evidence = "INELIGIBLE", el.evidence + [eligibility.AI_SAID_NO]
                    fit = lf
                except Exception as e:
                    notes.append(f"AI scoring failed, rules-based score kept ({type(e).__name__})")
            if el.status == "INELIGIBLE":
                stage = "filtered_out"
            elif fit.total < thresholds.review:
                stage = "low_fit"
            elif fit.total >= thresholds.apply and el.status == "ELIGIBLE" and not hits and not fit.unmet_mandatory:
                stage = "qualified"
            else:
                stage = "review"
                if el.status != "ELIGIBLE":
                    notes.append(records.VERIFY_HIRING.write(eligibility=wording.eligibility(el.status)))
                if fit.unmet_mandatory:
                    notes.append("unmet mandatory: " + "; ".join(fit.unmet_mandatory[:3]))
            got_further = stage == "qualified" and j["stage"] in freshness.PAST_QUALIFIED  # it stays as far as it got
            chosen = placement(j) is not None and stage != "filtered_out"  # board-moves 04: the Candidate chose it
            if got_further or chosen:
                stage, notes = j["stage"], [j["notes"]] if j["notes"] else []
            ats = self.assessment.match(self.llm, j) if past_prefilter and el.status != "INELIGIBLE" else None
            if ats:
                self.assessment.with_checks(j, ats, el)
            self.tracker.update_job(uid, stage=stage, role_tier=tier, eligibility=el.status, eligibility_evidence=el.summary,
                                    fit_score=fit.total, fit_breakdown=fit.parts, fit_method=fit.method,
                                    fit_explanation={**build_fit(fit, thresholds),
                                                     "inputs": freshness.recorded(self.inputs, freshness.FIT_INPUTS)},
                                    ats_explanation=ats,
                                    fit_reasons=json.dumps({"reasons": fit.reasons, "risks": fit.risks,
                                                            "unmet_mandatory": fit.unmet_mandatory,
                                                            "cover_letter_recommended": fit.cover_letter_recommended}, ensure_ascii=False),
                                    notes=" | ".join(notes))
            self.tracker.event(uid, "evaluated", records.EVALUATED.write(
                stage=stage, score=fit.total, method=fit.method, eligibility=el.status))
            if ats and before and before.get("tailoring"):
                self.assessment.keep_tailoring(self.llm, uid, before["tailoring"])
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

    def rescore(self, uids: list[str] | None = None, force: bool = False) -> dict:
        """Works the scores out again for the Jobs whose inputs changed since they were scored (`stale`), or for
        the Jobs given with `force`. Jobs past applying (applied, closed) keep theirs. A changed Fact bank, master CV
        or Preferences redo the Fit score, the ATS ratings and the checks (a posting's requirement analysis is reused
        while its text is unchanged); a changed way of working the ATS match out redoes only the ATS match
        (`ats_match_redone`), even when asked with `force` (`gmj rescore <job>`, as `gmj show` suggests), and only
        while the AI is there to (else the stored one stays, out of date: `ats_match_waiting`); changed Application
        answers redo only the checks, the one part reading them."""
        reading = freshness.ATS_READING_INPUT
        out = {"rescored": [], "ats_match_redone": [], "ats_match_waiting": [], "rechecked": []}
        refusal = self._onboarding_refusal()
        if refusal:
            return {**out, **refusal}
        rows = [self.tracker.job(u) for u in uids] if uids else self.tracker.jobs(stage=list(freshness.RESCORED))
        for j in rows:
            if j is None or j["stage"] not in freshness.RESCORED:
                continue
            changed = set(self.stale(j))
            if changed & freshness.RESCORED_FROM or (force and reading not in changed):
                self.evaluate([j["uid"]], force=True, age_filter=False)
                out["rescored"].append(j["uid"])
                continue
            if reading in changed:
                if self._redo_ats_match(j):  # its checks read the answers as they are now
                    out["ats_match_redone"].append(j["uid"])
                    continue
                out["ats_match_waiting"].append(j["uid"])
            if changed - {reading}:
                match = self.assessment.recheck(j)  # the checks, and the system's label that reads them
                self.tracker.update_job(j["uid"], ats_explanation=match)
                out["rechecked"].append(j["uid"])
        self.tracker.commit()
        return out

    def _redo_ats_match(self, j) -> bool:
        """Work the Job's ATS match out again on its own (the Fit score left as it is), reusing the posting's stored
        requirement analysis, with its checks and tailoring kept up to date; whether it could. An AI match stays as it
        is, out of date, while the AI isn't there to redo it or stops answering: a rough estimate never replaces it. A
        match the redo finds nothing for is kept, marked worked out, so it isn't tried again on every Run."""
        before = ats_match.ats_of(j)
        was_ai = bool(before) and not ats_match.is_rough(before)
        if was_ai and not self.llm.available:
            return False
        ats = self.assessment.match(self.llm, j)
        if was_ai and ats is not None and ats_match.is_rough(ats):  # the AI failed half-way
            return False
        if ats is None:
            self.tracker.update_job(j["uid"], ats_explanation=self.assessment.with_checks(j, before))
            return True
        self.tracker.update_job(j["uid"], ats_explanation=self.assessment.with_checks(j, ats))
        if before and before.get("tailoring"):
            self.assessment.keep_tailoring(self.llm, j["uid"], before["tailoring"])
        return True

    def recheck_eligibility(self) -> dict:
        """The rules' Eligibility worked out again for every checked Job not past applying, with no AI call, so a fix
        to the rules reaches the Jobs already found. A verdict the AI gave is kept: only the AI can work it out again.
        A Job the rules now find INELIGIBLE is filtered out ("filtered"); one they had filtered out and now let
        through is new again, for the next Run to evaluate ("renewed"); a Qualified Job they no longer find ELIGIBLE
        goes to Review ("to_review"); any other changed verdict is stored ("updated"). The uids of each."""
        out = {"filtered": [], "renewed": [], "to_review": [], "updated": []}
        for j in self.tracker.jobs(where="eligibility IS NOT NULL"):
            before = j["eligibility"]
            if j["stage"] in freshness.PAST_APPLYING or eligibility.by_ai(before, j["eligibility_evidence"]):
                continue
            el = eligibility.check(j["location"], j["workplace"], j["description"])
            if el.status == before:
                continue
            verdict = {"eligibility": el.status, "eligibility_evidence": el.summary}
            if el.status == "INELIGIBLE":
                change, fields = "filtered", {**verdict, "stage": "filtered_out"}
            elif before == "INELIGIBLE":
                if j["stage"] != "filtered_out" or j["role_tier"] in ("excluded", "none"):
                    continue  # filtered out for something else, which still holds
                change, fields = "renewed", {"stage": "new", "eligibility": None, "eligibility_evidence": None}
            elif j["stage"] == "qualified" and el.status != "ELIGIBLE":
                change, fields = "to_review", {**verdict, "stage": "review", "notes": records.VERIFY_HIRING.write(
                    eligibility=wording.eligibility(el.status))}
            else:
                change, fields = "updated", verdict
            self.tracker.update_job(j["uid"], **fields)
            self.tracker.event(j["uid"], "eligibility_rechecked",
                               records.RECHECKED.write(before=before, after=el.status))
            out[change].append(j["uid"])
        self.tracker.commit()
        return out

    def checks(self, j, el=None, limits=None) -> dict:
        """The separate checks shown next to a Job's ATS match (see Assessment.checks_for)."""
        return self.assessment.checks_for(j, el, limits)

    def stale(self, j) -> list[str]:
        """The inputs (fact_bank, master_cv, answers, preferences, ats_reading: see freshness) that changed since the
        Job's scores were worked out."""
        return freshness.changed(j, self.inputs)

    # ----------------------------------------------------------------- prepare
    def assess_cv(self, uid: str, cv_path: Path | None = None) -> cv_ats.CVAssessment:
        """The tailoring decision for the master CV (or another CV file, then not stored): see Assessment.assess_cv."""
        return self.assessment.assess_cv(self.llm, uid, cv_path)[0]

    def _write_letter(self, job, guidance: str = "") -> Path:
        """The Job's Cover letter written by the AI (the current one) through the fabrication guard; never before the
        Candidate's own Fact bank is there to write it from."""
        if self.s.onboarding_needed:
            raise RuntimeError(self.s.onboarding_needed)
        return gen_cover(self.s, self.llm, self.profile, self.tax, job, guidance)[0]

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
            self.tracker.update_job(j["uid"], stage="blocked", notes=f"{records.CV_REVIEW}: " + "; ".join(a.reasons))
            return {"status": "manual_review", "detail": a.reasons}
        cv_path, changes, tailored = build_cv(self.s, self.llm, self.profile, self.tax, self.tracker.job(j["uid"]), a)
        if tailored is not None:
            self.assessment.match_tailored(self.llm, j["uid"], tailored, Path(cv_path).name)
        fr = json.loads(j["fit_reasons"] or "{}") if j["fit_reasons"] else {}
        required = form_requires_cover or bool(j["cover_letter_required"])  # once known, the form keeps requiring one
        need, why = cover_needed(j["fit_score"], required, fr.get("cover_letter_recommended", False),
                                 int(self.s.get("cover_letter.auto_when_fit_at_least", 85)))
        letter, cover = cover_letter.state(j), None
        if letter in (cover_letter.DRAFT, cover_letter.APPROVED) and Path(j["cover_letter"]).is_file():
            cover, why = j["cover_letter"], "the letter already written is kept"  # and the Candidate's say over it
        elif letter == cover_letter.DROPPED and not required:
            why = "you dropped the Cover letter"
        else:
            letter = cover_letter.NOT_NEEDED
            if need:
                try:
                    cover, letter = self._write_letter(self.tracker.job(j["uid"])), cover_letter.DRAFT
                except Exception as e:
                    if required:
                        self.tracker.update_job(j["uid"], stage="blocked",
                                                notes=f"{records.COVER_LETTER_REQUIRED}: {e}",
                                                cover_letter_state=cover_letter.MISSING, cover_letter_required=1)
                        return {"status": "blocked", "detail": str(e)}
                    why += f" — skipped: {e}"
        self.tracker.update_job(j["uid"], cv_version=str(cv_path), cover_letter=str(cover) if cover else "",
                                cover_letter_state=letter, cover_letter_required=int(required))
        self.tracker.event(j["uid"], "prepared", records.PREPARED.write(cv=Path(cv_path).name, decision=a.decision,
                                                                        cover="yes" if cover else "no", why=why))
        self.tracker.commit()
        return {"status": "prepared", "cv": str(cv_path), "cover": str(cover) if cover else None,
                "decision": a.decision, "changes": changes, "cover_reason": why}

    # ------------------------------------------------------------------- apply
    def _approved(self, uid: str) -> dict:
        """The answers a form for this Job gets, by question (folded): the Candidate's answers to specific questions
        (see answers.approved), then their answers to this Job's own Pending questions."""
        approved = {fold(k): v for k, v in answers.approved(self.s).items()}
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
        """Qualified jobs, plus jobs a previous dry run prepared once you switch to assisted/auto, but for those whose
        Cover letter is a draft: they wait for the Candidate's approval."""
        rows = list(self.tracker.jobs(stage="qualified"))
        if mode != "dry_run":
            rows += [r for r in self.tracker.jobs(stage="prepared")
                     if (r["notes"] or "").startswith(("form filled, not submitted (dry run)", "materials ready"))
                     and cover_letter.state(r) != cover_letter.DRAFT]
        return rows

    def can_apply(self, j, mode: str) -> str | None:
        apply_t = self.s.thresholds.apply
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
        if mode == "auto" and self.tracker.applications_today() >= self.s.max_per_day:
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
        if mode != "dry_run" and cover_letter.state(j) == cover_letter.DRAFT:  # a preview may use it; nothing else
            return self._hold_for_letter(j)
        ctx = Context(answers=self.s.answers, contact=self.profile.data["contact"],
                      cv_path=j["cv_version"], cover_path=j["cover_letter"] or None, source=j["source"],
                      approved=self._approved(j["uid"]), free_text=self._drafter(j))
        res = engine.apply_to_job(j, ctx, mode, self.s, headless=self.s.get("apply.headless", True) if headless is None else headless)
        if (res.status == "blocked" and not j["cover_letter"]
                and any(b["reason"].startswith(records.COVER_LETTER_REQUIRED) for b in res.blocks)):
            prep = self.prepare(j["uid"], check_live=False, form_requires_cover=True)
            if prep.get("cover"):
                return self.apply(j["uid"], mode, headless)
        engine.log_result(self.tracker, j, res)
        self._record(j, res, mode)
        return {"status": res.status, "detail": res.detail, "blocks": res.blocks, "screenshots": res.screenshots}

    def _hold_for_letter(self, j) -> dict:
        """A Job whose Cover letter is a draft isn't sent: its materials wait, Ready once the Candidate approves the
        letter, drops it or has it rewritten and approved."""
        if j["stage"] not in ("blocked", "manual"):  # what else it waits on stays as it is
            self.tracker.update_job(j["uid"], stage="prepared", notes=LETTER_WAITS)
        self.tracker.event(j["uid"], "letter_held", Path(j["cover_letter"]).name)
        self.tracker.commit()
        return {"status": "prepared", "detail": LETTER_WAITS}

    def _record(self, j, res, mode: str) -> None:
        uid = j["uid"]
        cv_name = Path(j["cv_version"]).name if j["cv_version"] else ""
        cover_name = Path(j["cover_letter"]).name if j["cover_letter"] else "No"
        fu = add_business_days(date.today(), self.s.follow_up_days).isoformat()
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

    # ----------------------------------------------------------------- expiry (board-moves 06)
    NOT_APPLIED = ("low_fit", "review", "qualified", "prepared", "blocked", "manual")  # stages an old Job closes from

    def expire(self) -> list[str]:
        """Closes, as Expired, every tracked Job not applied to whose posting is older than the Candidate's limit
        (`search.expire_after_days`); a Job with no posting date is aged from when it was found. It can be put back
        from Closed. Returns the uids it closed."""
        limit, closed = self.s.expire_after_days, []
        timelines = self.tracker.timelines()
        for j in self.tracker.jobs(stage=list(self.NOT_APPLIED)):
            if _brought_back(timelines.get(j["uid"], [])):
                continue  # the Candidate put it back after it expired: it stays until they close it
            posted = days_old(j["published_at"])
            age = posted if posted is not None else days_old(j["discovered_at"])
            if age is None or age <= limit:
                continue
            said = f"{EXPIRED}, {'posted' if posted is not None else 'found'} {age} days ago"
            self.actions.close(j["uid"], EXPIRED, said)
            closed.append(j["uid"])
        self.tracker.commit()
        return closed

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
            tracked = self.tracker.jobs(stage=["qualified", "review", "prepared", "blocked", "manual"])
            out["closed"] = liveness.refresh(self.tracker, tracked)
        self.tracker.commit()
        return out
