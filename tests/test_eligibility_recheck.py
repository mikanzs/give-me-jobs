"""eligibility-fixes 03: a generic location field ("Anywhere in the World") is weak evidence. The AI's "no" may lower an
ELIGIBLE resting only on it, and a fix to the rules reaches the Jobs already found (`App.recheck_eligibility`)."""
from datetime import date, timedelta

from give_me_jobs.board.detail import happened
from give_me_jobs.filters import eligibility
from give_me_jobs.models import Job
from helpers import FIT_PAYLOAD, FakeAI, gmj_in_process

WORLD = "Anywhere in the World"


def _job(external_id: str, description: str, location: str = WORLD) -> Job:
    return Job(source="manual", external_id=external_id, company=f"Example {external_id}", title="Senior Product Manager",
               url=f"https://jobs.example/{external_id}", description=description, location=location,
               workplace="remote", published_at=(date.today() - timedelta(days=1)).isoformat())


def _added(app, *jobs: Job) -> list[str]:
    app.ingest(list(jobs))
    return [j.uid for j in jobs]


def _ai_says_no() -> FakeAI:
    return FakeAI({**FIT_PAYLOAD, "remote_eligibility": "no", "eligibility_quote": "", "requirements": [], "ratings": []})


def test_the_ais_no_lowers_an_eligible_resting_only_on_a_generic_location(app):
    [uid] = _added(app, _job("label", "Own the payments roadmap end to end."))
    app.llm = _ai_says_no()
    app.evaluate([uid], force=True)
    row = app.tracker.job(uid)
    assert (row["eligibility"], row["stage"]) == ("INELIGIBLE", "filtered_out")
    assert eligibility.AI_SAID_NO in row["eligibility_evidence"]


def test_the_ais_no_never_lowers_an_eligible_the_posting_s_words_support(app):
    [uid] = _added(app, _job("words", "Own the payments roadmap. We hire across Latin America, Brazil included."))
    app.llm = _ai_says_no()
    app.evaluate([uid], force=True)
    assert app.tracker.job(uid)["eligibility"] == "ELIGIBLE"


def test_a_stored_verdict_the_rules_now_read_differently_is_rechecked_without_the_ai(app):
    us, latam, applied = _added(app, _job("us", "Remote - USA\nOwn the roadmap."),
                                _job("latam", "Remote - USA\nOwn the roadmap. We hire across Latin America too."),
                                _job("applied", "Remote - USA\nOwn the roadmap."))
    for uid, stage in ((us, "qualified"), (latam, "qualified"), (applied, "applied")):  # read by the older rules
        app.tracker.update_job(uid, stage=stage, eligibility="ELIGIBLE",
                               eligibility_evidence="ELIGIBLE: Location on the posting: Anywhere in the World")
    app.llm = ai = FakeAI(available=True)

    done = app.recheck_eligibility()

    assert ai.sent == []
    assert (done["filtered"], done["to_review"]) == ([us], [latam])
    assert app.tracker.job(us)["stage"] == "filtered_out"
    assert app.tracker.job(us)["eligibility_evidence"].startswith("INELIGIBLE: Only hires in: USA")
    assert (app.tracker.job(latam)["stage"], app.tracker.job(latam)["eligibility"]) == ("review", "LIKELY")
    assert (app.tracker.job(applied)["stage"], app.tracker.job(applied)["eligibility"]) == ("applied", "ELIGIBLE")
    [event] = [e for e in app.tracker.timeline(us) if e["kind"] == "eligibility_rechecked"]
    assert happened(event) == ("Eligibility checked again with the updated rules: Doesn't hire where you live "
                               "(was Hires where you live)")


def test_a_job_the_rules_filtered_out_and_now_let_through_is_evaluated_again(app):
    [uid] = _added(app, _job("relocation", "No relocation needed: we hire across Latin America."))
    app.tracker.update_job(uid, stage="filtered_out", eligibility="INELIGIBLE", role_tier="core",
                           eligibility_evidence="INELIGIBLE: Requires relocation: …No relocation needed…")

    done = app.recheck_eligibility()

    assert done["renewed"] == [uid]
    assert (app.tracker.job(uid)["stage"], app.tracker.job(uid)["eligibility"]) == ("new", None)


def test_gmj_recheck_eligibility_says_what_changed(app):
    [us] = _added(app, _job("us", "Remote - USA\nOwn the roadmap."))
    app.tracker.update_job(us, stage="review", eligibility="ELIGIBLE",
                           eligibility_evidence="ELIGIBLE: Location on the posting: Anywhere in the World")
    app.tracker.commit()

    run = gmj_in_process("recheck-eligibility")

    assert run.exit_code == 0
    assert "Filtered out: the rules now find them ineligible (1)" in run.output
    assert f"{us[:8]}  Example us — Senior Product Manager · Only hires in: USA" in run.output
    again = gmj_in_process("recheck-eligibility")
    assert (again.exit_code, again.output) == (0, "Every Eligibility the rules give is up to date.\n")


def test_a_verdict_the_ai_gave_is_kept(app):
    lowered, raised = _added(app, _job("lowered", "Own the roadmap."), _job("raised", "Remote team. Own the roadmap.",
                                                                            location="Remote"))
    app.tracker.update_job(lowered, stage="filtered_out", eligibility="INELIGIBLE", role_tier="core",
                           eligibility_evidence=f"INELIGIBLE: Location on the posting: {WORLD}; {eligibility.AI_SAID_NO}")
    app.tracker.update_job(raised, stage="qualified", eligibility="ELIGIBLE",
                           eligibility_evidence='ELIGIBLE: The posting says: "We hire anywhere in Latin America."')

    done = app.recheck_eligibility()

    assert not any(done.values())
    assert app.tracker.job(lowered)["stage"] == "filtered_out"
    assert (app.tracker.job(raised)["stage"], app.tracker.job(raised)["eligibility"]) == ("qualified", "ELIGIBLE")


def test_a_job_you_moved_is_still_filtered_out_when_the_rules_find_it_doesnt_hire_where_you_live(app):
    """board-moves 04: a stage the Candidate chose stays, except that a role they can't take is filtered out."""
    us, latam = _added(app, _job("us", "Remote - USA\nOwn the roadmap."),
                       _job("latam", "Remote - USA\nOwn the roadmap. We hire across Latin America too."))
    for uid in (us, latam):
        app.tracker.update_job(uid, stage="qualified", eligibility="ELIGIBLE",
                               eligibility_evidence="ELIGIBLE: Location on the posting: Anywhere in the World")
        app.actions.place(uid, "manual")

    app.recheck_eligibility()

    assert app.tracker.job(us)["stage"] == "filtered_out"
    assert app.tracker.job(latam)["stage"] == "manual"
