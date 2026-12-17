"""gmj — command line interface."""
from __future__ import annotations

import json
import logging
import shutil
import sys
from pathlib import Path
from typing import Optional

import typer

from . import __version__
from .actions import STATUSES
from .config import load_settings

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Autonomous, guard-railed job search for remote Product roles open to Brazil/LATAM.")
sources_app = typer.Typer(help="Job sources.")
cv_app = typer.Typer(help="CV checks and tailoring.")
schedule_app = typer.Typer(help="Recurring runs (cron / Task Scheduler).")
interview_app = typer.Typer(help="Interview preparation.")
cover_letter_app = typer.Typer(help="Cover letters: read one, approve it, have it rewritten, or drop it.")
app.add_typer(sources_app, name="sources")
app.add_typer(cv_app, name="cv")
app.add_typer(cover_letter_app, name="cover-letter")
app.add_typer(schedule_app, name="schedule")
app.add_typer(interview_app, name="interview")


def _app():
    from .pipeline import App
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    return App(load_settings())


def _job(a, uid: str):
    j = a.tracker.job(uid)
    if not j:
        typer.echo(f"job '{uid}' not found (use the id prefix shown by `gmj jobs`)")
        raise typer.Exit(1)
    return j


def _require_fact_bank(a) -> None:
    """Commands that build material from the Candidate's own record stop until onboarding is done."""
    why = a.s.onboarding_needed
    if why:
        typer.echo(why)
        raise typer.Exit(1)


def _refused(ev: dict) -> bool:
    """Whether the evaluation was refused (no Fact bank yet); says why, and that the jobs wait for onboarding."""
    if ev.get("status") != "onboarding_needed":
        return False
    typer.echo(f"{ev['detail']}\nJobs are not scored until then: they stay new.")
    return True


def _print_jobs(rows, limit: int = 30) -> None:
    for r in rows[:limit]:
        typer.echo(f"{r['uid'][:8]}  {str(r['fit_score'] or '—'):>3}  {r['stage']:<12} {(r['eligibility'] or '—'):<10} "
                   f"{r['company'][:22]:<22} {r['title'][:52]}")
    if len(rows) > limit:
        typer.echo(f"... {len(rows) - limit} more")


# ---------------------------------------------------------------- setup
@app.command()
def init():
    """First run: create the tracker, check dependencies, run the baseline ATS check of the master CV."""
    from .cv.ats import baseline_report
    a = _app()
    typer.echo(f"tracker: {a.s.data_dir / 'tracker.db'}")
    if a.s.onboarding_needed:
        typer.echo(f"baseline ATS check skipped: {a.s.onboarding_needed}")
    else:
        out = a.s.data_dir / "reports" / "baseline_ats_master_cv.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(baseline_report(a.s.path("master_cv"), a.profile), encoding="utf-8")
        typer.echo(f"baseline ATS check: {out}")
    doctor()


@app.command()
def doctor():
    """Check what can be automated on this machine, and what is left to finish setting up (the Job board shows the
    same Finish setup checklist)."""
    from .doctor import checkup, label, summary, unused
    s = load_settings()
    found = checkup(s)
    item = {check.key: check for check in found}
    typer.echo(f"gmj {__version__}  root={s.root}")
    for key in ("fact_bank", "ai", "browser", "email"):
        typer.echo(f"  {item[key].label}: {item[key].line}")
    typer.echo(f"  LibreOffice (PDF export): {'ok' if shutil.which('soffice') or shutil.which('libreoffice') else 'not found (DOCX only)'}")
    typer.echo(f"  Apply mode: {s.get('apply.mode')}")
    for key in ("schedule", "answers"):
        typer.echo(f"  {item[key].label}: {item[key].line}")
    for place in item["answers"].facts["unanswered"]:  # each in plain words, as the board's checklist lists it
        required = " (most forms ask it)" if place in item["answers"].facts["required"] else ""
        typer.echo(f"     - {label(place)}{required}")
    ignored = unused(s) if s.path("answers").exists() else []
    if ignored:  # in the file, but read by nothing: named once, never as missing (board-design 07)
        named = ", ".join(label(place) for place in ignored)
        typer.echo(f"     In your answers file, but not used by the agent (nothing reads them): {named}")
    typer.echo(f"  Finish setup: {summary(found)}")


@sources_app.command("check")
def sources_check():
    """Ping every company board to watch (Preferences search.companies, else config/companies.yaml) and every
    enabled job board."""
    from .sources import discover
    s = load_settings()
    _, report = discover(s)
    for k, v in report.items():
        typer.echo(f"  {k:<30} {v}")


# ---------------------------------------------------------------- discovery & evaluation
@app.command()
def discover(from_file: Optional[Path] = typer.Option(None, help="Offline: JSON list of jobs"), evaluate: bool = True):
    """Fetch new jobs from all sources, de-duplicate, and score them."""
    from .sources import discover as disc, load_fixture
    a = _app()
    jobs, report = (load_fixture(from_file), {"file": str(from_file)}) if from_file else disc(a.s)
    st = a.ingest(jobs)
    typer.echo(f"fetched {len(jobs)} · new {st['new']} · known {st['known']} · duplicates {st['duplicate']}")
    for k, v in report.items():
        if not v.startswith("ok"):
            typer.echo(f"  source {k}: {v}")
    if evaluate:
        ev = a.evaluate()
        if _refused(ev):
            raise typer.Exit(1)
        typer.echo(f"evaluated {ev['evaluated']} · qualified {len(ev['qualified'])} · review {len(ev['review'])} · low fit {ev['low_fit']} · filtered {ev['filtered']}")


@app.command()
def add(url: str, company: str = typer.Option("", help="Company name"), jd_file: Optional[Path] = typer.Option(None, help="Job description text file"),
        title: str = typer.Option("", help="Job title (if the page can't be read)"), location: str = typer.Option("", help="Location/eligibility text"),
        posted: str = typer.Option("", help="When the posting was published, as YYYY-MM-DD (none when not given)")):
    """Add a job manually (LinkedIn, Wellfound, Workday, referrals...)."""
    from datetime import date
    from .sources import job_from_url
    if posted:
        try:
            published = date.fromisoformat(posted) if len(posted) == 10 else None
        except ValueError:
            published = None
        if published is None:
            typer.echo(f"Not added: --posted takes the posting's publication date as YYYY-MM-DD, not '{posted}'.")
            raise typer.Exit(1)
    a = _app()
    job = job_from_url(url, company=company, jd_text=jd_file.read_text(encoding="utf-8") if jd_file else "")
    if title:
        job.title = title
    if location:
        job.location = location
    if posted:
        job.published_at = published.isoformat()
    uid, outcome = a.tracker.upsert_job(job)
    _refused(a.evaluate([uid], force=True))
    typer.echo(f"{outcome}: {uid[:8]}")
    show(uid)


@app.command()
def evaluate(uid: Optional[str] = typer.Argument(None), all_new: bool = True):
    """(Re)score one job, or all new jobs."""
    a = _app()
    ev = a.evaluate([_job(a, uid)["uid"]], force=True) if uid else a.evaluate()
    if _refused(ev):
        raise typer.Exit(1)
    typer.echo(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in ev.items()}))


@app.command()
def rescore(uid: Optional[str] = typer.Argument(None, help="Job id; omit for every Job whose scores are out of date")):
    """Work scores out again after your Fact bank, master CV, Application answers or Preferences changed, or the way
    the ATS match is worked out was updated (the next Run does it too). With a job id, that Job is rescored even when
    it is up to date."""
    from .freshness import PAST_APPLYING, RESCORED, kept_why
    a = _app()
    j = _job(a, uid) if uid else None
    if j is not None and j["stage"] in PAST_APPLYING:
        typer.echo(f"Not rescored: {kept_why(j['stage'])}, so it keeps the scores it had then.")
        return
    if j is not None and j["stage"] not in RESCORED:
        typer.echo(f"Not rescored: {kept_why(j['stage'])}, so its scores aren't kept up to date "
                   f"(`gmj evaluate {j['uid'][:8]}` evaluates it from the start).")
        return
    done = a.rescore([j["uid"]], force=True) if j is not None else a.rescore()
    if _refused(done):
        raise typer.Exit(1)
    for key, what in (("rescored", "Fit score, ATS match and checks worked out again"),
                      ("reread", "ATS match worked out again (the way it is worked out was updated)"),
                      ("rechecked", "Checks worked out again (only your Application answers changed)")):
        if done[key]:
            n = len(done[key])
            typer.echo(f"{what} for {n} Job{'s' if n > 1 else ''}:")
            for r in (a.tracker.job(u) for u in done[key]):
                typer.echo(f"  {r['uid'][:8]}  {r['company']} — {r['title']}")
    waiting = [] if uid else [r for r in a.tracker.jobs(stage=list(RESCORED)) if "ats_reading" in a.stale(r)]
    if waiting:
        n = len(waiting)
        typer.echo(f"ATS match still to be worked out again for {n} Job{'s' if n > 1 else ''} (the way it is worked "
                   f"out was updated): it needs your AI option, so the next Run where it answers does it.")
    if not (done["rescored"] or done["reread"] or done["rechecked"] or waiting):
        typer.echo("Every score is up to date: nothing to rescore.")


@app.command("recheck-eligibility")
def recheck_eligibility():
    """Check Eligibility again with the current rules (no AI) for every Job not applied to yet, after the rules
    changed. A verdict the AI gave is kept."""
    from . import wording
    a = _app()
    done = a.recheck_eligibility()
    for key, what in (("filtered", "Filtered out: the rules now find them ineligible"),
                      ("renewed", "No longer filtered out: the next Run evaluates them"),
                      ("to_review", "Moved from Qualified to the review queue: Eligibility is no longer certain"),
                      ("updated", "Eligibility changed")):
        if done[key]:
            typer.echo(f"{what} ({len(done[key])}):")
            for r in (a.tracker.job(u) for u in done[key]):
                why = wording.eligibility_said(r)[:1]
                typer.echo(f"  {r['uid'][:8]}  {r['company']} — {r['title']}" + "".join(f" · {w}" for w in why))
    if not any(done.values()):
        typer.echo("Every Eligibility the rules give is up to date.")


@app.command()
def jobs(stage: Optional[str] = typer.Option(None, help="new|qualified|review|prepared|blocked|manual|applied|low_fit|filtered_out|closed"),
         limit: int = 30):
    """List tracked jobs (best first)."""
    a = _app()
    _print_jobs(a.tracker.jobs(stage=stage.split(",") if stage else ["qualified", "review", "prepared", "blocked", "manual", "applied"]), limit)


@app.command()
def show(uid: str):
    """Full detail: eligibility evidence, the Fit score and the ATS match explained, CV assessment."""
    from .ats_match import ats_of, render_ats
    from .explanation import fit_of, render_fit
    a = _app()
    j = _job(a, uid)
    typer.echo(f"\n{j['company']} — {j['title']}  [{j['uid'][:8]}]\n{j['url']}\napply: {j['apply_url']}  (ATS: {j['ats'] or 'unknown'})")
    from . import wording
    typer.echo(f"{wording.stage(j['stage'])} · published: {j['published_at']} · location: {j['location']}")
    application = a.tracker.application(j["uid"])
    if application:
        typer.echo(wording.application(application))
    typer.echo(f"Eligibility: {wording.eligibility_evidence(j)}")
    from .freshness import out_of_date
    stale = out_of_date(j, a.stale(j))
    if stale:
        typer.echo(stale)
    fit = fit_of(j, a.s.thresholds)
    if fit:
        typer.echo("\n".join(render_fit(fit, {b.id: b.text for b in a.profile.bullets})))
    ats = ats_of(j)
    if ats:
        typer.echo("\n".join(render_ats(ats, a.profile.references)))
    if j["cv_assessment"]:
        from .cv.ats import decision_words
        rep = json.loads(j["cv_report"])
        typer.echo(f"CV: {decision_words(j['cv_assessment'])} — " + " ".join(rep["reasons"]))
        typer.echo(f"   can be surfaced truthfully: {', '.join(rep['addable']) or 'nothing'} · "
                   f"not in your Fact bank, never added: {', '.join(rep['gaps']) or 'nothing'}")
    from .cover_letter import NOT_NEEDED
    letter = a.letters.state(j["uid"])
    if letter != NOT_NEEDED:
        typer.echo(f"Cover letter: {wording.cover_letter(letter)} (`gmj cover-letter show {j['uid'][:8]}`)")
    if j["notes"]:
        typer.echo(f"notes: {j['notes']}")


# ---------------------------------------------------------------- CV
@cv_app.command("check")
def cv_check(uid: Optional[str] = typer.Argument(None, help="Job id; omit for the baseline parsing check"),
             cv: Optional[Path] = typer.Option(None, help="CV file to check (default: master CV)")):
    """ATS parsing check (baseline) or full 3-dimension assessment against a job."""
    from .cv import ats
    a = _app()
    _require_fact_bank(a)
    if not uid:
        typer.echo(ats.baseline_report(cv or a.s.path("master_cv"), a.profile))
        return
    from .ats_match import headline, is_rough
    from .ats_models import headline as system_headline
    from .checks import MARKS, limits_text, readability
    j = _job(a, uid)
    # the master CV's decision is stored with the Job (when it passed Eligibility and the pre-filter)
    r, match = a.assessment.assess_cv(a.llm, j["uid"], cv)
    typer.echo(f"Decision: {ats.decision_words(r.decision)}\n  " + "\n  ".join(r.reasons))
    model = a.assessment.models.for_system(j["ats"])
    read = readability(cv or a.s.path("master_cv"), r.parsing, model.limits)  # the check the decision reads
    typer.echo(f"\n1) CV readability: {read['summary']} ({read['file']}; {limits_text(read['limits'])})")
    if match and match.get("system"):
        typer.echo(f"   Employer's system: {system_headline(match['system'], is_rough(match))}")
    for c in read["items"]:
        typer.echo(f"   {MARKS[c['status']]} {c['label']}: {c['detail']}")
    typer.echo(f"2) ATS match: {headline(match)}" if match else
               "2) ATS match: the posting states no requirement to match your CV against")
    typer.echo(f"   in your CV: {', '.join(r.covered) or '—'}\n   can be surfaced truthfully (your Fact bank proves it, "
               f"your CV doesn't name it): {', '.join(r.addable) or '—'}\n   not in your Fact bank (never added): "
               f"{', '.join(r.gaps) or '—'}")
    typer.echo("3) Qualifications:" if r.qualification else "3) Qualifications: nothing the posting asks of your record")
    for c in r.qualification:
        typer.echo(f"   {MARKS[c.status]} {ats.QUALIFICATION_LABELS[c.name]}: {c.detail}")


@cv_app.command("tailor")
def cv_tailor(uid: str):
    """Prepare the CV (and cover letter when it adds value) for a job."""
    from . import wording
    from .cv.ats import decision_words
    a = _app()
    r = a.prepare(_job(a, uid)["uid"], check_live=False)
    r["status"] = wording.prepared(r["status"])  # plain words, never the stored codes
    if "decision" in r:
        r["decision"] = decision_words(r["decision"])
    typer.echo(json.dumps(r, indent=2, ensure_ascii=False))


# ---------------------------------------------------------------- cover letters: a draft until you approve it
def _letter(uid: str, change: str, done: str, *args) -> None:
    """One change to a Job's Cover letter (the same operation the board makes); says why when it is refused."""
    from .actions import Refused
    a = _app()
    j = _job(a, uid)
    try:
        getattr(a.letters, change)(j["uid"], *args)
    except Refused as e:
        typer.echo(str(e))
        raise typer.Exit(1)
    typer.echo(done)


@cover_letter_app.command("show")
def cover_letter_show(uid: str):
    """Read a Job's Cover letter and where it stands (a draft is never sent until you approve it)."""
    from . import wording
    a = _app()
    j = _job(a, uid)
    typer.echo(wording.cover_letter(a.letters.state(j["uid"])))
    for paragraph in a.letters.text(j["uid"]):
        typer.echo(f"\n{paragraph}")


@cover_letter_app.command("approve")
def cover_letter_approve(uid: str):
    """Approve a Job's draft Cover letter: it is the letter sent with the application."""
    _letter(uid, "approve", "Approved: this letter is sent with the application.")


@cover_letter_app.command("rewrite")
def cover_letter_rewrite(uid: str, guidance: str = typer.Option("", help="What to change, in your own words")):
    """Have the AI write a Job's Cover letter again (or for the first time), checked against your Fact bank. The new
    letter is a draft: read it, then approve it."""
    _letter(uid, "rewrite", "Rewritten: read it (`gmj cover-letter show`), then approve it.", guidance)


@cover_letter_app.command("drop")
def cover_letter_drop(uid: str):
    """Apply to a Job without its Cover letter (only when the application form doesn't require one)."""
    _letter(uid, "drop", "Dropped: this Job is applied to without a Cover letter.")


# ---------------------------------------------------------------- apply
@app.command()
def apply(uid: str, mode: Optional[str] = typer.Option(None, help="dry_run | assisted | auto"),
          headed: bool = typer.Option(False, help="Show the browser")):
    """Apply to one job (guards: eligibility, score, duplicates, sensitive fields, CAPTCHA, confirmation)."""
    a = _app()
    r = a.apply(_job(a, uid)["uid"], mode=mode, headless=not headed)
    typer.echo(json.dumps(r, indent=2, ensure_ascii=False))


@app.command()
def pending():
    """Questions that blocked an application."""
    a = _app()
    qs = a.tracker.open_questions()
    if not qs:
        typer.echo("no open questions")
    for q in qs:
        j = a.tracker.job(q["job_uid"])
        typer.echo(f"[{q['id']}] {j['company'] if j else q['job_uid'][:8]}: {q['question'][:110]}\n      why: {q['reason']}"
                   + (f"\n      options: {q['options']}" if q["options"] not in (None, "[]") else ""))
    typer.echo("\nAnswer with: gmj answer <id> \"text\" [--remember]   (--remember keeps it in your Application answers, "
               "for every form that asks the same question)")


@app.command()
def answer(qid: int, text: str, remember: bool = typer.Option(False, help="Keep it in your Application answers, for "
                                                                          "every form that asks the same question")):
    """Answer a Pending question (then re-run `gmj apply <job>`)."""
    from .actions import Refused
    a = _app()
    try:
        a.actions.answer(qid, text, remember=remember)
    except Refused as e:
        typer.echo(str(e))
        raise typer.Exit(1)
    typer.echo("saved")


@app.command()
def status(uid: str, new_status: str = typer.Argument(..., help="|".join(STATUSES)),
           note: str = "", submitted: bool = typer.Option(False, help="Mark an Unconfirmed Application, or a Manual "
                                                                      "Job you applied to yourself, as Submitted "
                                                                      "(--note says what confirms it)")):
    """Record a status change you learned about (calls, portal updates, Jobs you applied to yourself)."""
    from .actions import Refused
    a = _app()
    j = _job(a, uid)
    try:
        if submitted:
            a.actions.confirm_submission(j["uid"], note, new_status)
        else:
            a.actions.record_status(j["uid"], new_status, note)
    except Refused as e:
        typer.echo(f"{e} (give it with --note)" if submitted and not note.strip() else str(e))
        raise typer.Exit(1)
    typer.echo("updated")


# ---------------------------------------------------------------- monitoring, reports
@app.command()
def monitor():
    """Read recruiting emails (read-only) and check whether tracked postings are still open."""
    a = _app()
    typer.echo(json.dumps(a.monitor(), indent=2, ensure_ascii=False))


@app.command()
def report(weekly: bool = False):
    """Write the daily (or weekly) report."""
    from . import reports
    a = _app()
    typer.echo((reports.weekly if weekly else reports.daily)(a))


@app.command("export")
def export_cmd():
    """Export the tracker to XLSX + CSV."""
    from .export import export
    for p in export(_app()):
        typer.echo(p)


@app.command("run-daily")
def run_daily(from_file: Optional[Path] = typer.Option(None, help="Offline: JSON list of jobs"),
              mode: Optional[str] = typer.Option(None, help="Override apply.mode"),
              scheduled: bool = typer.Option(False, "--scheduled",
                                             help="Started by the schedule: nobody is at the screen, so assisted "
                                                  "mode works as dry run")):
    """One Run: discover → evaluate (and rescore what is stale) → prepare → apply → monitor → export → report."""
    from . import runs
    try:
        this_run = runs.daily(_app(), from_file, mode, scheduled)
    except runs.RunInProgress as refused:  # one Run at a time, whoever started the other
        typer.echo(str(refused), err=True)
        raise typer.Exit(1)
    _refused(this_run["evaluate"])  # nothing was prepared or applied; the Run still ends cleanly, with its report
    for j, r in this_run["results"]:
        typer.echo(f"  {j['company'][:22]:<22} {j['title'][:45]:<45} → {r['status']}: {str(r.get('detail', ''))[:80]}")
    typer.echo(f"report: {this_run['report']}")


@app.command("run-weekly")
def run_weekly():
    """Weekly review: audit, responses, follow-ups, CV keyword gaps."""
    from . import reports
    a = _app()
    a.monitor()
    typer.echo(reports.weekly(a))


# ---------------------------------------------------------------- the board
@app.command()
def ui():
    """Open the Job board in your browser. It runs on this computer only; if it is already running, that one opens."""
    from .board import server, shortcut
    try:
        url, served = server.launch(load_settings())
    except Exception as e:  # started from the shortcut, nobody sees a terminal: say why where it is seen
        said = server.could_not_start(e)
        if shortcut.windowless():
            shortcut.message_box(said)
        else:
            typer.echo(said, err=True)
        raise typer.Exit(1)
    if served is None:
        typer.echo(f"The board is already running: {url}")
        return
    typer.echo(f"The board is running at {url} (only this computer can open it). Press Ctrl+C to stop it.")
    try:
        served.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        served.server_close()


# ---------------------------------------------------------------- scheduling
@schedule_app.command("install")
def schedule_install():
    import subprocess
    from . import scheduler
    try:
        typer.echo(scheduler.install(load_settings()))
    except (OSError, subprocess.CalledProcessError) as e:
        typer.echo(f"schedule not installed: {e}", err=True)
        raise typer.Exit(1)


@schedule_app.command("uninstall")
def schedule_uninstall():
    from . import scheduler
    typer.echo(scheduler.uninstall(load_settings()))


@schedule_app.command("show")
def schedule_show():
    from . import scheduler
    c = scheduler.commands(load_settings())
    if "wrappers" in c:  # keyed by file path, which JSON can't hold as a key
        c["wrappers"] = {str(path): body for path, body in c["wrappers"].items()}
    typer.echo(json.dumps(c, indent=2))


@app.command()
def daemon():
    """Run the schedule in the foreground (Docker / always-on machine)."""
    from . import scheduler
    s = load_settings()
    scheduler.daemon(s, lambda: run_daily(None, None, scheduled=True), run_weekly)


# ---------------------------------------------------------------- interviews
@interview_app.command("prep")
def interview_prep(uid: str):
    """Prep pack: requirements, angles, honest gaps, STAR story map, likely questions."""
    from . import interview
    a = _app()
    _require_fact_bank(a)
    typer.echo(interview.prep(a, _job(a, uid)))


@interview_app.command("mock")
def interview_mock(uid: str, kind: str = typer.Option("behavioral", help="behavioral|product_sense|execution|technical|ai_product"),
                   rounds: int = 5):
    """Interactive mock interview with rubric feedback (offline drill without an LLM)."""
    from . import interview
    a = _app()
    _require_fact_bank(a)
    typer.echo(interview.mock(a, _job(a, uid), kind, rounds))


@interview_app.command("case")
def interview_case(uid: str, kind: str = typer.Option("product", help="product|technical|presentation"),
                   prompt_file: Optional[Path] = typer.Option(None, help="Exercise prompt text")):
    """Scaffold a take-home / technical exercise / presentation."""
    from . import interview
    a = _app()
    _require_fact_bank(a)
    typer.echo(interview.case(a, _job(a, uid), kind, prompt_file.read_text(encoding="utf-8") if prompt_file else ""))


def _utf8_output() -> None:
    """Write UTF-8 to every destination. Redirected to a file, a pipe or a scheduled task's log, Windows would
    otherwise use its legacy code page and crash on the first '→'."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)  # absent when the stream is None or not a text file
        if reconfigure:
            reconfigure(encoding="utf-8", errors="replace")


def main():
    _utf8_output()
    app()


if __name__ == "__main__":
    main()
