"""The read-only Kanban: the board's columns, cards and header, and how it is served on the Candidate's machine.
Seam 2: the board's JSON interface, in-process, against a throwaway workspace with the fictional example candidate."""
import re
import shutil
import socket
import threading
from dataclasses import replace
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from give_me_jobs import db
from helpers import (ACME_RATINGS, ACME_REQUIREMENTS, day_words, evaluated, gmj_in_process, job_of, serving,
                     texts, tracked)

BEFORE = ["Qualified", "Review", "Ready", "Needs you"]
AFTER = ["Unconfirmed", "Submitted", "In process", "Offer", "Closed"]


def _sent(app, uid: str, submission: str, status: str, days_ago: int = 0) -> None:
    """The Job has an Application sent `days_ago`, with this submission status and current status, and a follow-up
    due two weeks after it was sent."""
    sent = date.today() - timedelta(days=days_ago)
    app.tracker.record_application(uid, submission_status=submission, current_status=status,
                                   application_date=sent.isoformat(),
                                   follow_up_date=(sent + timedelta(days=14)).isoformat())
    app.tracker.update_job(uid, stage="applied")


def test_the_board_shows_every_column_and_a_qualified_job_with_its_fit_score_and_word(app, sample_jobs, board):
    app.ingest(sample_jobs)
    app.evaluate()
    acme = job_of(app, "Acme AI")

    column, card = board.card("Acme AI")

    assert list(board.columns()) == BEFORE + AFTER
    assert column == "Qualified"
    assert (card["company"], card["title"]) == ("Acme AI", "Senior Product Manager, AI Platform")
    assert acme["fit_score"] >= 85
    assert card["fit"] == {"score": acme["fit_score"], "word": "Excellent", "chance": "high"}


STATES = {  # how a Job got where it is -> the column the board puts it in
    "qualified": ({"stage": "qualified"}, None, "Qualified"),
    "in the review queue": ({"stage": "review"}, None, "Review"),
    "prepared, no Cover letter": ({"stage": "prepared", "cover_letter": ""}, None, "Ready"),
    "prepared, with a draft Cover letter": ({"stage": "prepared", "cover_letter": "letter.docx"}, None, "Needs you"),
    "blocked": ({"stage": "blocked"}, None, "Needs you"),
    "manual": ({"stage": "manual"}, None, "Needs you"),
    "sent, unconfirmed": ({}, ("Pending", "Unconfirmed"), "Unconfirmed"),
    "submitted, no Response yet": ({}, ("Submitted", "Applied"), "Submitted"),
    "in review": ({}, ("Submitted", "In Review"), "In process"),
    "assessment": ({}, ("Submitted", "Assessment"), "In process"),
    "interview": ({}, ("Submitted", "Interview"), "In process"),
    "information requested": ({}, ("Submitted", "Info Requested"), "In process"),
    "offer": ({}, ("Submitted", "Offer"), "Offer"),
    "rejected": ({}, ("Submitted", "Rejected"), "Closed"),
    "withdrawn": ({}, ("Submitted", "Withdrawn"), "Closed"),
    "posting taken down": ({"stage": "closed"}, None, "Closed"),
    "not interested": ({"stage": "closed", "notes": "not interested"}, None, "Closed"),
    "low fit": ({"stage": "low_fit"}, None, "hidden"),
    "filtered out": ({"stage": "filtered_out"}, None, "hidden"),
    "not scored yet": ({"stage": "new"}, None, "hidden"),
}


@pytest.mark.parametrize("state", STATES)
def test_every_stage_and_application_status_has_its_column(app, sample_jobs, board, state):
    job, sent, column = STATES[state]
    uid = tracked(app, sample_jobs)
    if job:
        app.tracker.update_job(uid, **job)
    if sent:
        _sent(app, uid, *sent)

    assert board.card("Acme AI")[0] == column


def _questions(app, uid: str, *questions: str) -> None:
    for q in questions:
        app.tracker.add_question(uid, q, "text", [], "sensitive: needs your answer")


NEEDS = {  # what a Job in Needs you needs from the Candidate
    "questions": ({"stage": "blocked", "notes": "2 question(s) need your answer"},
                  ["Are you authorized to work in Brazil?", "Expected salary?"], "Answer 2 Pending questions"),
    "one question": ({"stage": "blocked", "notes": "1 question(s) need your answer"}, ["Expected salary?"],
                     "Answer 1 Pending question"),
    "a CV to review": ({"stage": "blocked", "notes": "CV manual review: the CV could not be parsed"}, [],
                       "Review the CV for this Job"),
    "a required Cover letter": ({"stage": "blocked", "notes": "cover letter required: the AI is not available"}, [],
                                "The form requires a Cover letter, and none could be written"),
    "own account": ({"stage": "manual", "notes": "site requires an account login — apply manually"}, [],
                    "Apply on the employer's site with your own account"),
    "a draft letter": ({"stage": "prepared", "cover_letter": "letter.docx"}, [], "Approve the Cover letter"),
}


@pytest.mark.parametrize("need", NEEDS)
def test_needs_you_says_what_each_job_needs_from_the_candidate(app, sample_jobs, board, need):
    job, questions, reason = NEEDS[need]
    uid = tracked(app, sample_jobs)
    app.tracker.update_job(uid, **job)
    _questions(app, uid, *questions)

    column, card = board.card("Acme AI")

    assert (column, card["reason"]) == ("Needs you", reason)


def test_answered_questions_no_longer_count_as_needed(app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    app.tracker.update_job(uid, stage="blocked")
    _questions(app, uid, "Are you authorized to work in Brazil?", "Expected salary?")
    app.tracker.answer_question(app.tracker.open_questions(uid)[0]["id"], "Yes")

    assert board.card("Acme AI")[1]["reason"] == "Answer 1 Pending question"


CLOSED = {  # why a Job is Closed
    "rejected": ({}, ("Submitted", "Rejected"), "Rejected"),
    "withdrawn": ({}, ("Submitted", "Withdrawn"), "Withdrawn by you"),
    "not interested": ({"stage": "closed", "notes": "not interested"}, None, "Not interested"),
    "taken down while tracked": ({"stage": "closed"}, None, "The posting was taken down"),
    "taken down before applying": ({"stage": "closed", "notes": "closed before applying: HTTP 404"}, None,
                                   "The posting was taken down"),
}


@pytest.mark.parametrize("why", CLOSED)
def test_closed_says_why_each_job_ended(app, sample_jobs, board, why):
    job, sent, reason = CLOSED[why]
    uid = tracked(app, sample_jobs)
    if job:
        app.tracker.update_job(uid, **job)
    if sent:
        _sent(app, uid, *sent)

    column, card = board.card("Acme AI")

    assert (column, card["reason"]) == ("Closed", reason)


# ------------------------------------------------- board-design 08: the departures list
ROUTES = {  # where a Job is -> its route of stops ("+" passed, "*" the stop it is at, "-" still ahead, "=" the stop a
    # Closed Job ended at: no longer a stop to act on), its status chip (text, tone) and whether its submission was
    # confirmed (the CONFIRMED stamp)
    "qualified": ("+Found *Qualified -Ready -Sent -Offer", ("Queued", "plain"), False),
    "in the review queue": ("+Found *Review -Ready -Sent -Offer", ("To review", "plain"), False),
    "prepared, no Cover letter": ("+Found +Qualified *Ready -Sent -Offer", ("Ready to send", "plain"), False),
    "prepared, with a draft Cover letter": ("+Found +Qualified *You -Sent -Offer", ("Approve letter", "go"), False),
    "manual": ("+Found +Qualified *You -Sent -Offer", ("Your account", "go"), False),
    "sent, unconfirmed": ("+Found +Qualified +Ready *Sent -Offer", ("Not confirmed", "warn"), False),
    "submitted, no Response yet": ("+Found +Qualified +Ready *Sent -Offer", None, True),
    "interview": ("+Found +Qualified +Ready +Sent *Reply", ("Interview", "plain"), True),
    "offer": ("+Found +Qualified +Ready +Sent *Offer", ("Offer", "plain"), True),
    "rejected": ("+Found +Qualified +Ready +Sent =Closed", ("Rejected", "plain"), True),
    "posting taken down": ("+Found =Closed", ("Taken down", "plain"), False),
    "not interested": ("+Found =Closed", ("Not interested", "plain"), False),
}
MARKS = {"passed": "+", "current": "*", "future": "-", "closed": "="}


@pytest.mark.parametrize("state", ROUTES)
def test_each_job_shows_its_route_of_stops_its_status_and_a_stamp_only_for_an_observed_confirmation(
        app, sample_jobs, board, state):
    job, sent, _ = STATES[state]
    route, status, confirmed = ROUTES[state]
    uid = tracked(app, sample_jobs)
    if job:
        app.tracker.update_job(uid, **job)
    if sent:
        _sent(app, uid, *sent)

    card = board.card("Acme AI")[1]

    assert " ".join(MARKS[stop["state"]] + stop["stop"] for stop in card["route"]) == route
    assert (card.get("status") and (card["status"]["text"], card["status"]["tone"])) == status
    assert card.get("confirmed", False) is confirmed


@pytest.mark.parametrize("need, short", [("questions", "2 questions"), ("one question", "1 question"),
                                         ("a CV to review", "Review CV"), ("a required Cover letter", "Letter needed"),
                                         ("own account", "Your account"), ("a draft letter", "Approve letter")])
def test_a_job_that_needs_you_says_what_in_a_word_or_two_on_its_status(app, sample_jobs, board, need, short):
    job, questions, _ = NEEDS[need]
    uid = tracked(app, sample_jobs)
    app.tracker.update_job(uid, **job)
    _questions(app, uid, *questions)

    assert board.card("Acme AI")[1]["status"] == {"text": short, "tone": "go"}


def test_a_submitted_job_whose_follow_up_is_due_says_so_on_its_status(app, sample_jobs, board):
    _sent(app, tracked(app, sample_jobs), "Submitted", "Applied", days_ago=16)

    assert board.card("Acme AI")[1]["status"] == {"text": "Follow up", "tone": "due"}


def test_the_next_decision_is_the_first_job_that_needs_you_and_how_many_more_wait(app, sample_jobs, board):
    app.ingest(sample_jobs)
    app.evaluate()
    app.tracker.update_job(job_of(app, "Acme AI")["uid"], stage="manual",
                           notes="site requires an account login — apply manually")
    app.tracker.update_job(job_of(app, "PayLatam")["uid"], stage="prepared", cover_letter="letter.docx")
    app.tracker.update_job(job_of(app, "BuildFast")["uid"], stage="blocked", notes="1 question(s) need your answer")
    _questions(app, job_of(app, "BuildFast")["uid"], "Expected salary?")
    served = board.board()
    first = next(c for c in served["columns"] if c["key"] == "needs_you")["cards"][0]

    assert served["next"] == {"key": first["key"], "company": first["company"], "title": first["title"],
                              "needs": first["reason"], "more": 2}


def test_the_next_decision_is_empty_when_nothing_needs_you(app, sample_jobs, board):
    tracked(app, sample_jobs)

    assert board.board()["next"] is None


def test_low_fit_and_filtered_out_jobs_sit_behind_the_toggle_with_why_each_was_dropped(app, sample_jobs, board):
    app.ingest(sample_jobs)
    app.evaluate()
    app.ingest([replace(j, external_id="late-1", company="LateCo")
                for j in sample_jobs if j.company == "PayLatam"])  # found, not scored yet

    hidden = board.board()["hidden"]

    assert hidden["name"] == "Low fit and filtered out"
    assert {c["company"]: c["reason"] for c in hidden["cards"]} == {
        "DataGmbH": "Low fit: its Fit score is below 65, the lowest the Review queue takes",
        "Gringo Corp": "Filtered out: Doesn't hire where you live (Only hires in: US)",
        "DevTools Inc": "Filtered out: Doesn't hire where you live (Must be located in the United States: …Own our API "
                        "platform roadmap and developer experience. You must be located in the United States to be "
                        "considered.…)",
        "Banco Grande": "Filtered out: Doesn't hire where you live (The location on the posting asks for office "
                        "attendance: São Paulo, Brazil - Hybrid)",
        "SaaSy": "Filtered out: not a role you're searching for (the title contains 'product marketing')",
        "OldCo": "Filtered out: the posting was 40 days old (your limit is 14 days)",
        "LateCo": "Not scored yet",
    }
    shown = [c["company"] for cards in board.columns().values() for c in cards]
    assert not set(shown) & {c["company"] for c in hidden["cards"]}


def test_a_card_shows_the_top_strengths_and_lacking_items_of_its_fit_explanation(app, sample_jobs, board):
    tracked(app, sample_jobs)

    card = board.card("Acme AI")[1]

    assert [s.split(":")[0] for s in card["strengths"]] == [
        "Product Management responsibilities and ownership", "Experience and seniority alignment",
        "Technical and domain alignment"]
    assert card["strengths"][0].startswith("Product Management responsibilities and ownership: the posting describes "
                                           "real product ownership (Product Strategy, Roadmapping")
    assert card["lacking"] == [
        "Company, product, and strategic alignment: you haven't set any preferred industries or signals in your "
        "Preferences",
        "Technical and domain alignment: required by the posting, not proven by your Fact bank: SaaS"]


def test_a_card_shows_the_ats_match_as_an_estimate_once_it_is_calculated(app, sample_jobs, board):
    tracked(app, sample_jobs)
    evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)  # the AI read the posting and rated the CV

    ats = board.card("Acme AI")[1]["ats"]
    assert (ats["percent"], ats["label"]) == (73, "Estimate (±10)")


def test_a_card_says_when_its_ats_match_is_only_a_rough_estimate(app, sample_jobs, board):
    tracked(app, sample_jobs)  # no AI: the rough estimate stands in

    assert board.card("Acme AI")[1]["ats"]["label"] == "Rough estimate (no AI)"


def test_a_card_leaves_the_ats_match_off_until_it_has_been_calculated(app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    app.tracker.update_job(uid, ats_explanation=None)  # scored before ATS matches were worked out
    app.ingest([j for j in sample_jobs if j.company == "Gringo Corp"])
    app.evaluate()  # filtered out before any ATS match

    assert "ats" not in board.card("Acme AI")[1]
    assert "ats" not in board.card("Gringo Corp")[1]
    assert "ATS" not in board.get("/api/board").text and "%" not in board.get("/api/board").text


CODES = re.compile(r"\b[a-z]+_[a-z_]+\b"  # snake_case: stage, mode, component and status codes, bullet ids
                   # verdict and decision codes as the code spells them ("Ready" is a stop on a Job's route)
                   r"|\b(?-i:ELIGIBLE|LIKELY|UNCLEAR|INELIGIBLE|READY|LIGHT_OPTIMIZATION|CUSTOM_CV|MANUAL_REVIEW)\b"
                   r"|\bAPP-\d|\bprepared\b|\bheuristic\b|In Review|Info Requested|\bPending\b(?! question)",
                   re.IGNORECASE)


def test_cards_carry_no_internal_ids_or_codes(app, sample_jobs, board):
    app.ingest(sample_jobs)
    app.evaluate()
    uid = {c: job_of(app, c)["uid"] for c in ("Acme AI", "PayLatam", "BuildFast", "TimeZoneCo", "Trappy")}
    app.tracker.update_job(uid["Acme AI"], stage="prepared", cover_letter="letter.docx")
    _sent(app, uid["PayLatam"], "Submitted", "Info Requested")
    _sent(app, uid["Trappy"], "Pending", "Unconfirmed")
    app.tracker.update_job(uid["BuildFast"], stage="manual", notes="site requires an account login — apply manually")
    app.tracker.update_job(uid["TimeZoneCo"], stage="blocked", notes="1 question(s) need your answer")
    _questions(app, uid["TimeZoneCo"], "Expected salary?")

    served = board.board()
    cards = [c for column in served["columns"] for c in column["cards"]] + served["hidden"]["cards"]
    shown = texts(cards)

    assert len(cards) == 11 and shown
    assert [t for t in shown if CODES.search(t)] == []
    ids = [r["uid"] for r in app.tracker.jobs()] + [a["app_id"] for a in app.tracker.applications()]
    assert [i for i in ids if any(i[:8] in t for t in [*shown, *(c["key"] for c in cards)])] == []


def _happened(monkeypatch, **ago) -> None:
    """What the agent records from now on happens this long ago (timedelta arguments)."""
    when = (datetime.now() - timedelta(**ago)).replace(microsecond=0).isoformat()
    monkeypatch.setattr(db, "now_iso", lambda: when)


def test_a_card_says_how_long_it_has_been_in_its_column(app, sample_jobs, board, monkeypatch):
    _happened(monkeypatch, days=10)
    app.ingest(sample_jobs)
    app.evaluate()
    acme, pay, build = (job_of(app, c)["uid"] for c in ("Acme AI", "PayLatam", "BuildFast"))
    _happened(monkeypatch, days=4)
    app.tracker.event(acme, "prepared", "cv=acme.docx (READY); cover=no (fit below 85)")  # tailored, still Qualified
    app.tracker.event(pay, "prepared", "cv=pay.docx (READY); cover=no (fit below 85)")
    app.tracker.update_job(pay, stage="prepared", notes="materials ready (offline run: not applied)")
    _happened(monkeypatch, hours=5)
    app.tracker.event(build, "apply_manual", '{"detail": "site requires an account login"}')
    app.tracker.update_job(build, stage="manual")

    assert board.card("Acme AI")[1]["in_column"] == "In this column for 10 days"
    assert board.card("PayLatam")[1]["in_column"] == "In this column for 4 days"
    assert board.card("BuildFast")[1]["in_column"] == "In this column for 5 hours"
    board.later(weeks=3)
    assert board.card("Acme AI")[1]["in_column"] == "In this column for 4 weeks"


def test_a_card_after_submitting_says_how_long_ago_it_was_sent_and_when_to_follow_up(app, sample_jobs, board,
                                                                                    monkeypatch):
    _happened(monkeypatch, days=12)
    acme = tracked(app, sample_jobs)
    _happened(monkeypatch, days=6)
    app.tracker.event(acme, "apply_submitted", '{"detail": "confirmation page seen"}')
    app.tracker.record_application(acme, submission_status="Submitted", current_status="Applied",
                                   application_date=(date.today() - timedelta(days=6)).isoformat(),
                                   follow_up_date=(date.today() + timedelta(days=8)).isoformat())
    app.tracker.update_job(acme, stage="applied")

    column, card = board.card("Acme AI")
    assert (column, card["in_column"], card["sent"]) == ("Submitted", "In this column for 6 days",
                                                         "Submitted 6 days ago")
    due = date.today() + timedelta(days=8)
    assert card["follow_up"] == {"text": f"Follow up on {day_words(due)}", "due": False}

    board.later(days=8)
    assert board.card("Acme AI")[1]["follow_up"] == {"text": "Follow up today", "due": True}
    board.later(days=9)
    assert board.card("Acme AI")[1]["follow_up"] == {"text": f"Follow-up due since {day_words(due)}",
                                                     "due": True}

    board.later()
    _happened(monkeypatch, days=2)
    app.tracker.set_status(acme, "Interview", "first call booked")
    column, card = board.card("Acme AI")
    assert (column, card["in_column"], card["sent"], card["response"]) == (
        "In process", "In this column for 2 days", "Submitted 6 days ago", "Interview")
    assert "follow_up" not in card


def test_an_unconfirmed_card_says_it_was_sent_not_submitted(app, sample_jobs, board):
    acme = tracked(app, sample_jobs)
    _sent(app, acme, "Pending", "Unconfirmed", days_ago=1)

    column, card = board.card("Acme AI")
    assert (column, card["sent"]) == ("Unconfirmed", "Sent yesterday, not confirmed")
    assert card["follow_up"]["due"] is False


# ------------------------------------------------- local security
def _own(board) -> str:
    return board.server.url.rstrip("/")


@pytest.mark.parametrize("host", ["evil.example", "evil.example:{port}", "127.0.0.1.evil.example:{port}",
                                  "192.168.0.10:{port}", "localhost.:{port}", "127.0.0.1:1"])
def test_a_request_naming_a_host_other_than_this_machine_is_refused(board, host):
    port = board.server.server_address[1]

    for path in ("/", "/api/board"):
        response = board.get(path, headers={"Host": host.format(port=port)})
        assert response.status_code == 403, (path, response.text)
        assert "only from this computer" in response.json()["error"]


@pytest.mark.parametrize("host", ["127.0.0.1:{port}", "localhost:{port}"])
def test_the_board_answers_its_own_loopback_address(board, host):
    port = board.server.server_address[1]

    assert board.get("/api/board", headers={"Host": host.format(port=port)}).status_code == 200


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://127.0.0.1:1", "http://localhost.evil:80"])
def test_a_request_from_another_site_is_refused(board, origin):
    response = board.get("/api/board", headers={"Origin": origin})

    assert response.status_code == 403
    assert "another site" in response.json()["error"]
    assert board.get("/api/board", headers={"Origin": _own(board)}).status_code == 200


def test_a_state_changing_call_needs_the_page_token_and_the_pages_own_origin(board):
    token = board.token()
    refused = {
        "no token": {"Origin": _own(board)},
        "another token": {"Origin": _own(board), "X-Board-Token": token[::-1]},
        "no origin": {"X-Board-Token": token},
        "another origin": {"Origin": "https://evil.example", "X-Board-Token": token},
    }
    for why, headers in refused.items():
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            response = board.http.request(method, "/api/board", headers=headers, json={})
            assert response.status_code == 403, (why, method, response.text)

    allowed = board.http.post("/api/board", headers={"Origin": _own(board), "X-Board-Token": token}, json={})
    assert allowed.status_code == 405  # past the guard: the read-only board takes no changes yet


def test_a_refused_change_is_always_answered_whatever_it_carries(board):
    large = {"padding": "x" * 250_000}  # just under the largest change the board reads

    answers = [board.http.post("/api/board", headers={"Origin": _own(board)}, json=large) for _ in range(40)]

    assert [response.status_code for response in answers] == [403] * 40  # never a connection reset instead
    assert all("only from the board's own page" in response.json()["error"] for response in answers)


def test_each_launch_has_its_own_token(workspace, board):
    from give_me_jobs.board import server
    from give_me_jobs.config import load_settings
    other = server.start(load_settings(workspace), ports=[0])
    try:
        assert other.token != board.server.token and board.token() == board.server.token
    finally:
        other.server_close()


def test_no_secret_is_ever_served(app, sample_jobs, workspace, monkeypatch):
    secrets = {"ANTHROPIC_API_KEY": "sk-ant-fake-0123456789", "IMAP_PASSWORD": "fake-mail-password-42",
               "OPENAI_API_KEY": "sk-fake-openai-9876"}
    for name, value in secrets.items():  # in the environment, and in the workspace's .env
        monkeypatch.setenv(name, value)
    (workspace / ".env").write_text("".join(f"{k}={v}\n" for k, v in secrets.items()), encoding="utf-8")
    tracked(app, sample_jobs)

    with serving(workspace) as board:
        responses = [board.get(path) for path in ("/", "/api/board", "/api/nothing", "/api/board?x=1")]
        responses.append(board.get("/api/board", headers={"Host": "evil.example"}))

    assert [r.status_code for r in responses] == [200, 200, 404, 200, 403]
    for response in responses:
        assert not [s for s in secrets.values() if s in response.text or s in str(response.headers)]


def test_the_page_loads_nothing_from_outside_this_machine(board):
    response = board.get("/")
    page = response.text

    assert response.status_code == 200 and response.headers["Content-Type"].startswith("text/html")
    assert "://" not in page and "@import" not in page and "url(" not in page and "import(" not in page
    tags = " ".join(re.findall(r"<[a-zA-Z][^>]*>", page))
    links = re.findall(r"""\s(?:src|href|action|srcset|poster|data)\s*=\s*["']?([^"'\s>]*)""", tags, re.IGNORECASE)
    assert [link for link in links if not link.startswith(("#", "data:", "/")) or link.startswith("//")] == []
    policy = response.headers["Content-Security-Policy"]
    assert "default-src 'none'" in policy and "connect-src 'self'" in policy
    nonce = re.search(r"'nonce-([^']+)'", policy).group(1)
    assert re.findall(r"<(script|style)\b([^>]*)>", page) and all(
        f'nonce="{nonce}"' in attributes for _, attributes in re.findall(r"<(script|style)\b([^>]*)>", page))
    assert "<script src" not in page and "<link" not in page.replace('<link rel="icon" href="data:,">', "")


def test_the_page_shows_the_board_in_the_glossarys_words(board):
    page = board.get("/").text

    for words in ("Job board", "Before submitting", "After submitting", "/api/board"):
        assert words in page


# ------------------------------------------------- gmj ui: start the board, or reuse the one running
def _free_ports(n: int) -> list[int]:
    """`n` loopback ports nothing listens on (free a moment ago)."""
    sockets = [socket.socket() for _ in range(n)]
    for s in sockets:
        s.bind(("127.0.0.1", 0))
    ports = [s.getsockname()[1] for s in sockets]
    for s in sockets:
        s.close()
    return ports


def _launch(workspace, ports):
    from give_me_jobs.board import server
    from give_me_jobs.config import load_settings
    return server.launch(load_settings(workspace), ports=ports)


def test_ui_starts_the_board_on_its_port_and_opens_it_in_the_browser(workspace, browser_opened):
    first, second = _free_ports(2)

    url, served = _launch(workspace, [first, second, 0])
    try:
        assert (url, served.port) == (f"http://127.0.0.1:{first}/", first)
        assert browser_opened == [url]
    finally:
        served.server_close()


def test_ui_reuses_the_board_already_running_for_this_workspace(workspace, browser_opened):
    first, second = _free_ports(2)
    with serving(workspace, ports=(second,)) as running:  # it fell back to the second port when it started

        url, served = _launch(workspace, [first, second, 0])

        assert (url, served) == (running.server.url, None)
        assert browser_opened == [running.server.url]
        assert running.board()["columns"]


class _SomethingElse(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"app": "something else"}')

    def log_message(self, *args):
        pass


def test_ui_falls_back_to_another_port_when_its_own_is_taken(workspace, tmp_path, browser_opened):
    first, second, third = _free_ports(3)
    other_program = ThreadingHTTPServer(("127.0.0.1", first), _SomethingElse)
    threading.Thread(target=other_program.serve_forever, daemon=True).start()
    other_workspace = tmp_path / "another"
    shutil.copytree(workspace / "config", other_workspace / "config")
    try:
        with serving(other_workspace, ports=(second,)):  # another workspace's board is not this one's

            url, served = _launch(workspace, [first, second, third, 0])

        served.server_close()
        assert (served.port, browser_opened) == (third, [url])
    finally:
        other_program.shutdown()
        other_program.server_close()


def test_gmj_ui_opens_the_running_board_and_leaves_it_running(workspace, browser_opened, monkeypatch):
    from give_me_jobs.board import server
    port, = _free_ports(1)
    monkeypatch.setattr(server, "PORTS", [port])
    with serving(workspace, ports=(port,)) as running:

        result = gmj_in_process("ui")

        assert result.exit_code == 0, result.output
        assert f"The board is already running: {running.server.url}" in result.output
        assert browser_opened == [running.server.url]
        assert running.board()["columns"]

