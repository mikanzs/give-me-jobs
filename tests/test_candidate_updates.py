"""The Candidate's own updates to the tracker (seam 1: the agent core against a throwaway workspace): a status they
learned about, a submission they confirm, a Pending question they answer, a Job they're not interested in. The CLI
and the board call the same operations, so the two never disagree."""
import pytest

from give_me_jobs.actions import Refused
from give_me_jobs.textutil import today

from helpers import gmj_in_process, job_of, remembered


def _at_stage(app, sample_jobs, company: str, stage: str) -> str:
    """One sample Job, tracked and at this stage; its uid."""
    app.ingest([j for j in sample_jobs if j.company == company])
    uid = job_of(app, company)["uid"]
    app.tracker.update_job(uid, stage=stage)
    return uid


def _application(app, uid: str):
    return app.tracker.applications("a.job_uid=?", (uid,))[0]


def _timeline(app, uid: str) -> list[tuple[str, str]]:
    return [(e["kind"], e["detail"]) for e in app.tracker.timeline(uid)]


def test_confirming_an_application_you_made_yourself_records_it_as_submitted(app, sample_jobs):
    uid = _at_stage(app, sample_jobs, "PayLatam", "manual")  # its site needs the Candidate's own account

    app.actions.confirm_submission(uid, "I applied myself on their site")

    application = _application(app, uid)
    assert (application["submission_status"], application["current_status"], application["application_date"]) == (
        "Submitted", "Applied", today())
    assert application["confirmation_evidence"] == "confirmed by you: I applied myself on their site"
    assert application["follow_up_date"] > today()  # a follow-up is due, as for an application the agent sent
    assert app.tracker.job(uid)["stage"] == "applied"
    assert ("submitted", "confirmed by you: I applied myself on their site") in _timeline(app, uid)


def test_confirming_an_unconfirmed_application_keeps_when_it_was_sent(app, sample_jobs):
    uid = _at_stage(app, sample_jobs, "Acme AI", "applied")
    app.tracker.record_application(uid, submission_status="Pending", current_status="Unconfirmed",
                                   application_date="2026-11-02", follow_up_date="2026-11-16",
                                   cv_version="AcmeAI_SeniorProductManagerAIPlatform_CV_2026-11-02.docx")

    app.actions.confirm_submission(uid, "confirmation email, application id GH-48213")

    application = _application(app, uid)
    assert (application["submission_status"], application["current_status"]) == ("Submitted", "Applied")
    assert application["confirmation_evidence"] == "confirmed by you: confirmation email, application id GH-48213"
    assert (application["application_date"], application["follow_up_date"], application["cv_version"]) == (
        "2026-11-02", "2026-11-16", "AcmeAI_SeniorProductManagerAIPlatform_CV_2026-11-02.docx")
    assert len(app.tracker.applications("a.job_uid=?", (uid,))) == 1  # the same Application, never a second one


def test_a_submission_is_never_confirmed_without_evidence(app, sample_jobs):
    uid = _at_stage(app, sample_jobs, "PayLatam", "manual")

    with pytest.raises(Refused) as refused:
        app.actions.confirm_submission(uid, "  ")
    with pytest.raises(Refused):
        app.actions.confirm_submission(uid, "application id GH-48213", "Ghosted")

    assert "what confirms" in str(refused.value)
    assert app.tracker.application(uid) is None
    assert app.tracker.job(uid)["stage"] == "manual"


def test_a_response_you_learned_about_is_recorded_in_the_timeline(app, sample_jobs):
    uid = _at_stage(app, sample_jobs, "Acme AI", "manual")
    app.actions.confirm_submission(uid, "application id GH-48213")

    app.actions.record_status(uid, "Interview", "call with the hiring manager on Friday")

    assert _application(app, uid)["current_status"] == "Interview"
    assert _timeline(app, uid)[-1] == ("status", "Interview call with the hiring manager on Friday")


def test_a_status_is_one_the_tracker_knows_whatever_its_case(app, sample_jobs):
    uid = _at_stage(app, sample_jobs, "Acme AI", "manual")
    app.actions.confirm_submission(uid, "application id GH-48213")

    app.actions.record_status(uid, "in review")
    with pytest.raises(Refused) as refused:
        app.actions.record_status(uid, "Ghosted")

    assert _application(app, uid)["current_status"] == "In Review"
    assert str(refused.value) == ("'Ghosted' is not a status: use one of Applied, In Review, Assessment, Interview, "
                                  "Info Requested, Offer, Rejected, Withdrawn, Offer Accepted, Offer Declined.")
    assert ("status", "Ghosted") not in _timeline(app, uid)


def test_a_status_needs_an_application(app, sample_jobs):
    uid = _at_stage(app, sample_jobs, "PayLatam", "qualified")

    with pytest.raises(Refused) as refused:
        app.actions.record_status(uid, "Interview")

    assert "no Application" in str(refused.value)
    assert not [kind for kind, _ in _timeline(app, uid) if kind == "status"]


def test_a_job_you_are_not_interested_in_is_closed_with_that_reason(app, sample_jobs):
    uid = _at_stage(app, sample_jobs, "PayLatam", "qualified")

    app.actions.dismiss(uid)
    with pytest.raises(Refused):  # once is enough
        app.actions.dismiss(uid)

    job = app.tracker.job(uid)
    assert (job["stage"], job["notes"]) == ("closed", "not interested")
    assert _timeline(app, uid)[-1] == ("closed", "not interested")
    assert _timeline(app, uid).count(("closed", "not interested")) == 1


def test_an_update_to_a_job_the_tracker_doesnt_know_is_refused(app):
    for update in (lambda: app.actions.dismiss("0000ffff"), lambda: app.actions.record_status("0000ffff", "Offer"),
                   lambda: app.actions.confirm_submission("0000ffff", "application id GH-48213")):
        with pytest.raises(Refused, match="Job not found"):
            update()
    assert not app.tracker.applications()


def test_a_dismissed_jobs_pending_questions_no_longer_wait_on_you(app, sample_jobs):
    uid = _at_stage(app, sample_jobs, "PayLatam", "blocked")
    other = _at_stage(app, sample_jobs, "Acme AI", "blocked")
    for job in (uid, other):
        app.tracker.add_question(job, "Do you require visa sponsorship?", "select", ["Yes", "No"], "visa sponsorship")

    app.actions.dismiss(uid)

    assert [q["job_uid"] for q in app.tracker.open_questions()] == [other]
    listed = [line for line in gmj_in_process("pending").output.splitlines() if line.startswith("[")]
    assert len(listed) == 1 and "] Acme AI: Do you require visa sponsorship?" in listed[0]


def _blocked_on(app, sample_jobs, company: str, *questions: str) -> tuple[str, list[int]]:
    """One sample Job, Blocked on these Pending questions; its uid and the questions' ids."""
    uid = _at_stage(app, sample_jobs, company, "blocked")
    for q in questions:
        app.tracker.add_question(uid, q, "text", None, "not in your Application answers")
    return uid, [q["id"] for q in app.tracker.open_questions(uid)]


def test_answering_the_last_pending_question_unblocks_the_job(app, sample_jobs):
    uid, (notice, salary) = _blocked_on(app, sample_jobs, "PayLatam", "Notice period?", "Expected salary (BRL)?")

    app.actions.answer(notice, "30 days")
    still_blocked = app.tracker.job(uid)["stage"]
    app.actions.answer(salary, "To be discussed")

    assert (still_blocked, app.tracker.job(uid)["stage"]) == ("blocked", "qualified")
    assert app.tracker.answered(uid) == {"Notice period?": "30 days", "Expected salary (BRL)?": "To be discussed"}
    assert [e for e in _timeline(app, uid) if e[0] in ("answered", "unblocked")] == [
        ("answered", "Notice period?"), ("answered", "Expected salary (BRL)?"),
        ("unblocked", "every Pending question answered")]


def test_a_pending_question_is_answered_with_something(app, sample_jobs):
    uid, (notice,) = _blocked_on(app, sample_jobs, "PayLatam", "Notice period?")

    with pytest.raises(Refused) as blank:
        app.actions.answer(notice, "   ")
    with pytest.raises(Refused) as unknown:
        app.actions.answer(notice + 1, "30 days")

    assert "empty" in str(blank.value) and str(unknown.value) == "question not found"
    assert [q["id"] for q in app.tracker.open_questions(uid)] == [notice]
    assert app.tracker.job(uid)["stage"] == "blocked"


# ------------------------------------------------- the CLI calls the same operations and says what it always said
def test_gmj_status_confirms_a_submission_and_records_responses(app, sample_jobs):
    uid = _at_stage(app, sample_jobs, "PayLatam", "manual")

    no_evidence = gmj_in_process("status", uid[:8], "Applied", "--submitted")
    confirmed = gmj_in_process("status", uid[:8], "Applied", "--submitted", "--note", "I applied myself on their site")
    interview = gmj_in_process("status", uid[:8], "interview", "--note", "call on Friday")
    unknown = gmj_in_process("status", uid[:8], "Ghosted")

    assert (no_evidence.exit_code, confirmed.exit_code, interview.exit_code, unknown.exit_code) == (1, 0, 0, 1)
    assert "what confirms the submission" in no_evidence.output and "--note" in no_evidence.output
    assert confirmed.output == interview.output == "updated\n"
    assert unknown.output.startswith("'Ghosted' is not a status")
    application = _application(app, uid)
    assert (application["submission_status"], application["current_status"], application["confirmation_evidence"]) == (
        "Submitted", "Interview", "confirmed by you: I applied myself on their site")
    assert [e for e in _timeline(app, uid) if e[0] in ("submitted", "status")] == [
        ("submitted", "confirmed by you: I applied myself on their site"), ("status", "Applied"),
        ("status", "Interview call on Friday")]


def test_gmj_answer_saves_an_answer_and_can_reuse_it(app, sample_jobs):
    uid, (notice,) = _blocked_on(app, sample_jobs, "PayLatam", "Notice period?")

    saved = gmj_in_process("answer", str(notice), "30 days", "--remember")
    missing = gmj_in_process("answer", str(notice + 1), "30 days")

    assert (saved.exit_code, saved.output) == (0, "saved\n")
    assert (missing.exit_code, missing.output) == (1, "question not found\n")
    assert app.tracker.job(uid)["stage"] == "qualified"
    assert remembered(app.s.root) == {"Notice period?": "30 days"}  # one of the Application answers now


def test_a_job_already_applied_to_is_withdrawn_not_dismissed(app, sample_jobs):
    uid = _at_stage(app, sample_jobs, "Acme AI", "applied")
    app.tracker.record_application(uid, submission_status="Pending", current_status="Unconfirmed",
                                   application_date="2026-11-02")

    with pytest.raises(Refused) as refused:
        app.actions.dismiss(uid)

    assert "Withdrawn" in str(refused.value)
    assert app.tracker.job(uid)["stage"] == "applied"
    assert ("closed", "not interested") not in _timeline(app, uid)


def test_an_offer_ends_as_accepted_or_declined_only_once_it_is_an_offer(app, sample_jobs):
    """board-moves 04: `gmj status` keeps the board's rule: accepted and declined end an Offer, nothing else."""
    uid = _at_stage(app, sample_jobs, "Acme AI", "manual")
    app.actions.confirm_submission(uid, "application id GH-48213")

    with pytest.raises(Refused) as refused:
        app.actions.record_status(uid, "Offer Accepted")
    app.actions.record_status(uid, "Offer")
    app.actions.record_status(uid, "Offer Declined")

    assert str(refused.value) == "Only an Offer can be accepted or declined: record the Offer first."
    assert _application(app, uid)["current_status"] == "Offer Declined"
