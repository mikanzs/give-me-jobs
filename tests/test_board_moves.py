"""Updates by dragging: the Candidate drags a card to record what happened (a Response, an Offer, a rejection, a
withdrawal, a submission they confirm, a Job they're not interested in), and every other move is refused with a
plain reason. Seam 2: the board's JSON interface, in-process, against a throwaway workspace with the fictional example
candidate, then what the CLI and the reports say afterwards."""
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from helpers import gmj_in_process, tracked


def _sent(app, uid: str, submission: str = "Submitted", status: str = "Applied", days_ago: int = 3) -> None:
    """The Job has an Application the agent sent `days_ago`, with this submission status and current status."""
    sent = date.today() - timedelta(days=days_ago)
    app.tracker.record_application(uid, submission_status=submission, current_status=status,
                                   application_date=sent.isoformat(),
                                   follow_up_date=(sent + timedelta(days=14)).isoformat())
    app.tracker.update_job(uid, stage="applied")


def _move(board, company: str, to: str, **details):
    """Drags the company's card to the column `to` (its key), as the page does: from the page's own origin, with its
    token, and the details the move needs (evidence, response, ended)."""
    _, card = board.card(company)
    return board.change("/api/move", {"card": card["key"], "to": to, **details})


def _show(uid: str) -> str:
    result = gmj_in_process("show", uid[:8])
    assert result.exit_code == 0, result.output
    return result.output


def test_dragging_a_submitted_card_into_in_process_records_the_response(app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    _sent(app, uid)

    moved = _move(board, "Acme AI", "in_process", response="interview")

    assert (moved.status_code, moved.json()) == (200, {"column": "In process"})
    column, card = board.card("Acme AI")
    assert (column, card["response"]) == ("In process", "Interview")
    assert "Application: Submitted · Response: Interview" in _show(uid)


def test_moving_into_in_process_asks_which_response_it_is(app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    _sent(app, uid)

    unsaid = _move(board, "Acme AI", "in_process")
    unknown = _move(board, "Acme AI", "in_process", response="ghosted")

    assert unsaid.status_code == unknown.status_code == 409
    assert unsaid.json() == unknown.json() == {
        "error": "Say which Response it is: in review, assessment, interview, or information requested.",
        "needs": "response",
        "choices": [{"key": "in_review", "label": "In review"}, {"key": "assessment", "label": "Assessment"},
                    {"key": "interview", "label": "Interview"},
                    {"key": "information_requested", "label": "Information requested"}]}
    assert board.card("Acme AI")[0] == "Submitted"
    assert "Application: Submitted · No Response yet" in _show(uid)


AMONG_SENT = {  # a sent Application's status, the move -> the column it lands in, what it says, what the CLI says
    "an offer": ("Applied", "offer", {}, "Offer", None, "Offer"),
    "an offer after an interview": ("Interview", "offer", {}, "Offer", None, "Offer"),
    "a rejection": ("In Review", "closed", {"ended": "rejected"}, "Closed", "Rejected", "Closed: Rejected"),
    "a withdrawal": ("Offer", "closed", {"ended": "withdrawn"}, "Closed", "Withdrawn by you",
                     "Closed: Withdrawn by you"),
    "a rejection without a Response first": ("Applied", "closed", {"ended": "rejected"}, "Closed", "Rejected",
                                             "Closed: Rejected"),
    "a Closed one back in process": ("Rejected", "in_process", {"response": "assessment"}, "In process", None,
                                     "Response: Assessment"),
    "an offer back in process": ("Offer", "in_process", {"response": "information_requested"}, "In process", None,
                                 "Response: Information requested"),
}


@pytest.mark.parametrize("what", AMONG_SENT)
def test_a_card_moves_among_submitted_in_process_offer_and_closed(app, sample_jobs, board, what):
    status, to, details, column, reason, said = AMONG_SENT[what]
    uid = tracked(app, sample_jobs)
    _sent(app, uid, "Submitted", status)

    moved = _move(board, "Acme AI", to, **details)

    assert (moved.status_code, moved.json()) == (200, {"column": column})
    where, card = board.card("Acme AI")
    assert (where, card.get("reason")) == (column, reason)
    assert card["in_column"] == "In this column for less than an hour"  # the move is in its timeline
    assert f"Application: Submitted · {said}" in _show(uid)


def _timeline(board, company: str = "Acme AI") -> list[str]:
    """What the card detail's timeline says happened to the company's Job, oldest first."""
    opened = board.get(f"/api/cards/{board.card(company)[1]['key']}")
    assert opened.status_code == 200, opened.text
    return [event["what"] for event in opened.json()["timeline"]]


def test_every_move_appears_in_the_jobs_timeline(app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    _manual(app, uid)
    dismissed = tracked(app, sample_jobs, "PayLatam")

    moves = [_move(board, "Acme AI", "submitted", evidence="I applied myself on their site"),
             _move(board, "Acme AI", "in_process", response="interview"), _move(board, "Acme AI", "offer"),
             _move(board, "Acme AI", "closed", ended="withdrawn"),
             _move(board, "PayLatam", "closed", ended="not_interested")]

    assert [moved.status_code for moved in moves] == [200] * 5
    assert _timeline(board)[-5:] == ["Submitted, confirmed by you: I applied myself on their site",
                                     "No Response yet", "Response: Interview", "Offer", "Closed: Withdrawn by you"]
    assert _timeline(board, "PayLatam")[-1] == "Closed: you're not interested"
    assert app.tracker.job(dismissed)["stage"] == "closed"


def test_moving_back_into_submitted_keeps_the_confirmation_that_was_seen(app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    _sent(app, uid, "Submitted", "In Review")
    app.tracker.record_application(uid, confirmation_evidence="thank you page, application id GH-48213")

    moved = _move(board, "Acme AI", "submitted", evidence="the recruiter said it's back in the pile")

    assert (moved.status_code, moved.json()) == (200, {"column": "Submitted"})
    assert "Application: Submitted (thank you page, application id GH-48213)" in _show(uid)
    assert "Submitted, confirmed by you: the recruiter said it's back in the pile" in _timeline(board)


def _manual(app, uid: str) -> None:
    app.tracker.update_job(uid, stage="manual", notes="site requires an account login — apply manually")


def test_a_manual_job_you_applied_to_yourself_moves_to_submitted_with_your_evidence(app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    _manual(app, uid)
    assert board.card("Acme AI")[0] == "Needs you"

    moved = _move(board, "Acme AI", "submitted", evidence="I applied myself on their site")

    assert (moved.status_code, moved.json()) == (200, {"column": "Submitted"})
    column, card = board.card("Acme AI")
    assert (column, card["sent"]) == ("Submitted", "Submitted today")
    assert card["in_column"] == "In this column for less than an hour"
    assert ("Application: Submitted (confirmed by you: I applied myself on their site) · No Response yet"
            in _show(uid))
    report = gmj_in_process("report")
    assert report.exit_code == 0, report.output
    daily = Path(report.output.strip()).read_text(encoding="utf-8")
    assert "- Submitted (confirmed): **1**" in daily and "(confirmed by you: I applied myself on their site)" in daily


def test_an_unconfirmed_application_moves_to_submitted_with_your_evidence_and_keeps_when_it_was_sent(
        app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    _sent(app, uid, "Pending", "Unconfirmed", days_ago=3)

    moved = _move(board, "Acme AI", "submitted", evidence="confirmation email, application id GH-48213")

    assert (moved.status_code, moved.json()) == (200, {"column": "Submitted"})
    column, card = board.card("Acme AI")
    assert (column, card["sent"]) == ("Submitted", "Submitted 3 days ago")
    assert ("Application: Submitted (confirmed by you: confirmation email, application id GH-48213) · "
            "No Response yet") in _show(uid)


INTO_SUBMITTED = {  # a card that may move into Submitted, once you say what confirms the submission
    "Unconfirmed": lambda app, uid: _sent(app, uid, "Pending", "Unconfirmed"),
    "Needs you": _manual,
    "In process": lambda app, uid: _sent(app, uid, "Submitted", "Interview"),
    "Closed": lambda app, uid: _sent(app, uid, "Submitted", "Rejected"),
}


@pytest.mark.parametrize("column", INTO_SUBMITTED)
@pytest.mark.parametrize("evidence", [None, "   "])
def test_moving_into_submitted_without_evidence_is_refused(app, sample_jobs, board, column, evidence):
    uid = tracked(app, sample_jobs)
    INTO_SUBMITTED[column](app, uid)
    before = _show(uid)

    moved = _move(board, "Acme AI", "submitted", **({} if evidence is None else {"evidence": evidence}))

    assert (moved.status_code, moved.json()) == (409, {
        "error": "Say what confirms the submission: an application id, a confirmation email, or that you applied "
                 "yourself on their site.",
        "needs": "evidence"})
    assert board.card("Acme AI")[0] == column
    assert _show(uid) == before


BEFORE_SUBMITTING = {  # a Job in a column before submitting: how it got there
    "Qualified": {"stage": "qualified"},
    "Review": {"stage": "review"},
    "Ready": {"stage": "prepared", "cover_letter": ""},
    "Needs you, with a draft Cover letter": {"stage": "prepared", "cover_letter": "letter.docx"},
    "Needs you, Blocked": {"stage": "blocked", "notes": "1 question(s) need your answer"},
    "Needs you, Manual": {"stage": "manual", "notes": "site requires an account login — apply manually"},
}


@pytest.mark.parametrize("state", BEFORE_SUBMITTING)
def test_a_job_you_are_not_interested_in_moves_from_before_submitting_to_closed(app, sample_jobs, board, state):
    uid = tracked(app, sample_jobs)
    app.tracker.update_job(uid, **BEFORE_SUBMITTING[state])
    assert board.card("Acme AI")[0] == state.split(",")[0]

    moved = _move(board, "Acme AI", "closed", ended="not_interested")

    assert (moved.status_code, moved.json()) == (200, {"column": "Closed"})
    column, card = board.card("Acme AI")
    assert (column, card["reason"]) == ("Closed", "Not interested")
    assert card["in_column"] == "In this column for less than an hour"
    shown = _show(uid)
    assert "Closed ·" in shown and "notes: not interested" in shown and "Application:" not in shown
    assert uid[:8] not in gmj_in_process("jobs").output and uid[:8] in gmj_in_process("jobs", "--stage", "closed").output


def test_closing_a_job_asks_how_it_ended(app, sample_jobs, board):
    qualified, sent = tracked(app, sample_jobs), tracked(app, sample_jobs, "PayLatam")
    _sent(app, sent, "Submitted", "Interview")

    dismissed = [_move(board, "Acme AI", "closed", **details) for details in ({}, {"ended": "rejected"})]
    ended = [_move(board, "PayLatam", "closed", **details) for details in ({}, {"ended": "not_interested"})]

    assert {r.status_code for r in dismissed + ended} == {409}
    assert dismissed[0].json() == dismissed[1].json() == {
        "error": "Closing it here means you're not interested: it will never be applied to.", "needs": "ended",
        "choices": [{"key": "not_interested", "label": "Not interested"}]}
    assert ended[0].json() == ended[1].json() == {
        "error": "Say how it ended: rejected, or withdrawn by you.", "needs": "ended",
        "choices": [{"key": "rejected", "label": "Rejected"}, {"key": "withdrawn", "label": "Withdrawn by you"}]}
    assert (board.card("Acme AI")[0], board.card("PayLatam")[0]) == ("Qualified", "In process")


def test_moves_among_the_columns_after_submitting_show_in_the_reports(app, sample_jobs, board):
    acme, paylatam = tracked(app, sample_jobs), tracked(app, sample_jobs, "PayLatam")
    _sent(app, acme)
    _sent(app, paylatam)

    _move(board, "Acme AI", "offer")
    _move(board, "PayLatam", "closed", ended="rejected")

    report = gmj_in_process("report", "--weekly")
    assert report.exit_code == 0, report.output
    weekly = Path(report.output.strip()).read_text(encoding="utf-8")
    assert "- Responses this week: **2**" in weekly
    assert "  - Acme AI: Offer" in weekly and "  - PayLatam: Rejected" in weekly


AGENT_MANAGED = {  # a column only the agent moves cards into -> why a card can't be dragged there
    "qualified": "The agent puts a Job in Qualified from its Fit score and Eligibility: a card can't be moved there.",
    "review": "The agent puts a Job in the Review queue when it needs your judgement first: a card can't be moved "
              "there.",
    "ready": "A Job becomes Ready once the agent has prepared its application materials and you've approved any "
             "Cover letter: a card can't be moved there.",
    "needs_you": "The agent puts a Job in Needs you when it is waiting on you: a card can't be moved there.",
    "unconfirmed": "Only a submission the agent sent without seeing it confirmed is Unconfirmed: a card can't be "
                   "moved there.",
}
FROM = {  # a card in each kind of column, and how it got there
    "Review": lambda app, uid: app.tracker.update_job(uid, stage="review"),
    "Submitted": lambda app, uid: _sent(app, uid),
    "In process": lambda app, uid: _sent(app, uid, "Submitted", "Interview"),
    "Closed": lambda app, uid: _sent(app, uid, "Submitted", "Rejected"),
}


@pytest.mark.parametrize("start,to", [(s, t) for s in FROM for t in AGENT_MANAGED if (s, t) != ("Review", "review")])
def test_moves_into_the_columns_the_agent_manages_are_refused_with_a_reason(app, sample_jobs, board, start, to):
    uid = tracked(app, sample_jobs)
    FROM[start](app, uid)
    before = _show(uid)

    moved = _move(board, "Acme AI", to, evidence="I applied myself on their site", response="interview",
                  ended="not_interested")

    assert (moved.status_code, moved.json()) == (409, {"error": AGENT_MANAGED[to]})
    assert board.card("Acme AI")[0] == start
    assert _show(uid) == before


NOT_SENT = "This Job hasn't been submitted: a Response or an Offer comes only once its Application is Submitted."
ONLY_YOURS = ("Only a Job you apply to yourself on the employer's site (Manual), or an Application that is "
              "Unconfirmed, can be moved into Submitted.")
CONFIRM_FIRST = "This Application is Unconfirmed: move it into Submitted first, saying what confirms the submission."
NEVER_SENT = "This Job was closed without an Application: there is nothing sent to update."
IMPOSSIBLE = {  # a card in a column, the move -> why it is refused
    "a Qualified Job into In process": ({"stage": "qualified"}, None, "in_process", NOT_SENT),
    "a Ready Job into Offer": ({"stage": "prepared", "cover_letter": ""}, None, "offer", NOT_SENT),
    "a Manual Job into In process": ({"stage": "manual", "notes": "site requires an account login — apply manually"},
                                     None, "in_process", NOT_SENT),
    "a Qualified Job into Submitted": ({"stage": "qualified"}, None, "submitted", ONLY_YOURS),
    "a Review Job into Submitted": ({"stage": "review"}, None, "submitted", ONLY_YOURS),
    "a Blocked Job into Submitted": ({"stage": "blocked", "notes": "1 question(s) need your answer"}, None,
                                     "submitted", ONLY_YOURS),
    "an Unconfirmed one into In process": ({}, ("Pending", "Unconfirmed"), "in_process", CONFIRM_FIRST),
    "an Unconfirmed one into Offer": ({}, ("Pending", "Unconfirmed"), "offer", CONFIRM_FIRST),
    "an Unconfirmed one into Closed": ({}, ("Pending", "Unconfirmed"), "closed", CONFIRM_FIRST),
    "one you weren't interested in into Submitted": ({"stage": "closed", "notes": "not interested"}, None,
                                                     "submitted", NEVER_SENT),
    "a taken-down one into In process": ({"stage": "closed"}, None, "in_process", NEVER_SENT),
    "a taken-down one into Offer": ({"stage": "closed"}, None, "offer", NEVER_SENT),
    "a Submitted one into Submitted": ({}, ("Submitted", "Applied"), "submitted", "It is already in Submitted."),
    "a Closed one into Closed": ({}, ("Submitted", "Rejected"), "closed", "It is already in Closed."),
    "into a column the board doesn't have": ({}, ("Submitted", "Applied"), "archive",
                                             "The board has no such column. Reload the board and try again."),
    "a low-fit one from behind the toggle": ({"stage": "low_fit"}, None, "closed",
                                             "Low-fit and filtered-out Jobs are never applied to: their cards can't "
                                             "be moved."),
}


@pytest.mark.parametrize("what", IMPOSSIBLE)
def test_every_other_move_is_refused_with_a_reason(app, sample_jobs, board, what):
    job, sent, to, reason = IMPOSSIBLE[what]
    uid = tracked(app, sample_jobs)
    if job:
        app.tracker.update_job(uid, **job)
    if sent:
        _sent(app, uid, *sent)
    column = board.card("Acme AI")[0]
    before = _show(uid)

    moved = _move(board, "Acme AI", to, evidence="I applied myself on their site", response="interview",
                  ended="rejected")

    assert (moved.status_code, moved.json()) == (409, {"error": reason})
    assert board.card("Acme AI")[0] == column
    assert _show(uid) == before


def test_a_card_no_longer_on_the_board_is_refused(app, sample_jobs, board):
    tracked(app, sample_jobs)
    page = board.get("/").text
    token = re.search(r'<meta name="board-token" content="([^"]+)">', page).group(1)
    headers = {"Origin": board.server.url.rstrip("/"), "X-Board-Token": token}

    gone = board.http.post("/api/move", json={"card": "0123456789abcdef", "to": "closed"}, headers=headers)
    unreadable = board.http.post("/api/move", content=b"not json", headers=headers)

    assert (gone.status_code, gone.json()) == (
        409, {"error": "This Job isn't on the board any more. Reload the board."})
    assert (unreadable.status_code, unreadable.json()) == (
        400, {"error": "The board couldn't read this change. Reload the board and try again."})


def test_a_move_without_the_page_token_is_refused_and_changes_nothing(app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    _sent(app, uid)
    _, card = board.card("Acme AI")

    moved = board.http.post("/api/move", json={"card": card["key"], "to": "offer"},
                            headers={"Origin": board.server.url.rstrip("/")})

    assert moved.status_code == 403
    assert board.card("Acme AI")[0] == "Submitted"


def test_a_move_the_page_could_not_have_sent_is_refused_with_a_reason(app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    _sent(app, uid)

    nowhere = _move(board, "Acme AI", ["closed"])
    no_response = _move(board, "Acme AI", "in_process", response=["interview"])

    assert (nowhere.status_code, nowhere.json()["error"]) == (
        409, "The board has no such column. Reload the board and try again.")
    assert (no_response.status_code, no_response.json()["needs"]) == (409, "response")
    assert board.card("Acme AI")[0] == "Submitted"


# board-moves 02: each row says where it can go, and the board accepts exactly those moves
LOW_FIT = "Low-fit and filtered-out Jobs are never applied to: their cards can't be moved."
STAGES = ["qualified", "review", "ready", "needs_you", "unconfirmed", "submitted", "in_process", "offer", "closed"]
WHERE_IT_CAN_GO = {  # a row in a stage -> (how it got there, the stages it can move to, why it can't move at all)
    "a Qualified Job": (({"stage": "qualified"}, None), ["closed"], None),
    "a Manual Job": (({"stage": "manual", "notes": "site requires an account login — apply manually"}, None),
                     ["submitted", "closed"], None),
    "an Unconfirmed one": (({}, ("Pending", "Unconfirmed")), ["submitted"], None),
    "a Submitted one": (({}, ("Submitted", "Applied")), ["in_process", "offer", "closed"], None),
    "an In process one": (({}, ("Submitted", "Interview")), ["submitted", "offer", "closed"], None),
    "one you weren't interested in": (({"stage": "closed", "notes": "not interested"}, None), [], NEVER_SENT),
    "a low-fit one": (({"stage": "low_fit"}, None), [], LOW_FIT),
}


def _placed(app, sample_jobs, how) -> str:
    job, sent = how
    uid = tracked(app, sample_jobs)
    if job:
        app.tracker.update_job(uid, **job)
    if sent:
        _sent(app, uid, *sent)
    return uid


@pytest.mark.parametrize("what", WHERE_IT_CAN_GO)
def test_each_row_lists_the_stages_it_can_move_to_or_why_it_cant_move(app, sample_jobs, board, what):
    how, stages, why = WHERE_IT_CAN_GO[what]
    _placed(app, sample_jobs, how)

    card = board.card("Acme AI")[1]

    assert card["moves"] == stages
    assert card.get("unmovable") == why


@pytest.mark.parametrize("what,to", [(w, t) for w in WHERE_IT_CAN_GO for t in STAGES])
def test_the_board_accepts_a_move_exactly_when_the_row_lists_its_stage(app, sample_jobs, board, what, to):
    how, stages, _ = WHERE_IT_CAN_GO[what]
    _placed(app, sample_jobs, how)
    ended = "rejected" if how[1] else "not_interested"

    moved = _move(board, "Acme AI", to, evidence="I applied myself on their site", response="interview", ended=ended)

    accepted = moved.status_code == 200 or "needs" in moved.json()
    assert accepted == (to in stages), moved.json()
