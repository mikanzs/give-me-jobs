"""Cover letter approval: a prepared Cover letter is a draft until the Candidate approves it; only an approved letter
is ever sent. Seam 1: the agent core against a throwaway workspace with the fictional example candidate, and the CLI
in-process; then Seam 2: the board's JSON interface, in-process. The AI is faked, and so is the apply step's browser."""
import re
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from give_me_jobs import pipeline
from give_me_jobs.actions import Refused
from give_me_jobs.apply import engine
from give_me_jobs.apply.engine import ApplyResult
from helpers import FakeAI, gmj_in_process, job_of, serving

LETTER = {  # the AI's Cover letter for Acme AI, every fact from the example candidate's Fact bank
    "opening": "As a Product Manager with 8+ years in fintech and payments, I was drawn to how Acme AI automates "
               "back-office workflows with LLM agents.",
    "career": "At Arara Pagamentos I launched instant payouts over Pix, processing R$ 4.2 billion in the first year.",
    "achievements": [
        {"title": "AI agents that shortened risk reviews",
         "body": "I built Claude agents that cut merchant risk reviews from 3 days to 4 hours."},
        {"title": "Payouts platform from pilot to general availability",
         "body": "I led the payouts API platform to general availability as the team grew to 11."}],
    "tie": "Both show how I ship agentic workflows in regulated B2B products."}


def _tracked(app, sample_jobs, company: str = "Acme AI") -> str:
    """This company's sample Job found and evaluated; its uid."""
    app.ingest([j for j in sample_jobs if j.company == company])
    app.evaluate()
    return job_of(app, company)["uid"]


def test_preparing_a_job_worth_a_letter_writes_a_draft(app, sample_jobs):
    uid = _tracked(app, sample_jobs)  # Fit score 91: worth a letter
    app.llm = FakeAI(LETTER)

    prepared = app.prepare(uid, check_live=False)

    assert prepared["cover"]
    assert app.letters.state(uid) == "draft"


def test_a_job_not_worth_a_letter_needs_none(app, sample_jobs):
    uid = _tracked(app, sample_jobs, "PayLatam")  # below the letter's Fit score, and no form asking for one
    app.llm = ai = FakeAI(LETTER)

    app.prepare(uid, check_live=False)

    assert app.letters.state(uid) == "not_needed"
    assert ai.sent == []


def test_a_required_letter_that_cant_be_written_blocks_the_job(app, sample_jobs):
    uid = _tracked(app, sample_jobs)  # no AI: no letter can be written

    prepared = app.prepare(uid, check_live=False, form_requires_cover=True)

    assert prepared["status"] == "blocked"
    assert app.letters.state(uid) == "missing"
    assert app.tracker.job(uid)["stage"] == "blocked"


def test_a_letter_recorded_without_the_candidates_approval_is_a_draft(app, sample_jobs, tmp_path):
    uid = _tracked(app, sample_jobs)
    app.prepare(uid, check_live=False)  # no AI: no letter
    app.tracker.update_job(uid, cover_letter=str(tmp_path / "letter.docx"))  # one recorded some other way

    assert app.letters.state(uid) == "draft"


def _drafted(app, sample_jobs, form_requires_cover: bool = False) -> str:
    """Acme AI found, evaluated and prepared with a draft Cover letter; its uid."""
    uid = _tracked(app, sample_jobs)
    app.llm = FakeAI(LETTER)
    app.prepare(uid, check_live=False, form_requires_cover=form_requires_cover)
    return uid


def test_approving_a_draft_makes_it_the_letter_that_is_sent(app, sample_jobs):
    uid = _drafted(app, sample_jobs)

    app.letters.approve(uid)

    assert app.letters.state(uid) == "approved"


def test_only_a_draft_can_be_approved(app, sample_jobs):
    uid = _drafted(app, sample_jobs)
    app.letters.approve(uid)
    plain = _tracked(app, sample_jobs, "PayLatam")
    app.prepare(plain, check_live=False)

    with pytest.raises(Refused, match="already approved"):
        app.letters.approve(uid)
    with pytest.raises(Refused, match="no Cover letter to approve"):
        app.letters.approve(plain)


def test_a_letter_the_form_doesnt_require_can_be_dropped(app, sample_jobs):
    uid = _drafted(app, sample_jobs)

    app.letters.drop(uid)

    assert app.letters.state(uid) == "dropped"
    assert not app.tracker.job(uid)["cover_letter"]  # nothing left to attach


def test_a_letter_the_form_requires_cant_be_dropped(app, sample_jobs):
    uid = _drafted(app, sample_jobs, form_requires_cover=True)

    with pytest.raises(Refused, match="requires a Cover letter"):
        app.letters.drop(uid)
    assert app.letters.state(uid) == "draft"


REWRITTEN = dict(LETTER, tie="Both show how I take regulated B2B products from pilot to general availability.")


def test_a_rewrite_follows_the_candidates_guidance_and_is_a_new_draft(app, sample_jobs):
    uid = _drafted(app, sample_jobs)
    app.letters.approve(uid)
    app.llm = ai = FakeAI(REWRITTEN)

    app.letters.rewrite(uid, "End on the payouts platform, not on AI agents.")

    assert app.letters.state(uid) == "draft"  # the rewritten letter waits for approval again
    assert REWRITTEN["tie"] in app.letters.text(uid)
    assert len(ai.sent) == 1 and "End on the payouts platform, not on AI agents." in ai.sent[0]


def test_a_rewrite_claiming_what_the_fact_bank_doesnt_hold_is_refused_and_the_letter_kept(app, sample_jobs):
    uid = _drafted(app, sample_jobs)
    app.letters.approve(uid)
    before = app.letters.text(uid)
    fabricated = dict(LETTER, career="I grew revenue 300% at a SaaS unicorn.")
    app.llm = FakeAI([fabricated, fabricated])  # it makes the same claim when asked to fix it

    with pytest.raises(Refused, match="Fact bank"):
        app.letters.rewrite(uid, "Say I grew revenue 300%.")

    assert app.letters.state(uid) == "approved"
    assert app.letters.text(uid) == before


def _browser(monkeypatch) -> list:
    """The apply step's browser, faked: it fills each form it opens and, unless in dry run, sends it with a
    confirmation seen. Records the Cover letter each form was given (None: none)."""
    given = []

    def fill(job, ctx, mode, settings, headless=True):
        given.append(ctx.cover_path)
        if mode == "dry_run":
            return ApplyResult("prepared", "form filled, not submitted (dry run)")
        return ApplyResult("submitted", "confirmation observed: thank you page", confirmation="thank you page")

    monkeypatch.setattr(engine, "apply_to_job", fill)
    return given


@pytest.mark.parametrize("mode", ["assisted", "auto"])
def test_assisted_and_auto_never_send_a_draft(app, sample_jobs, monkeypatch, mode):
    uid = _drafted(app, sample_jobs)
    given = _browser(monkeypatch)

    app.apply(uid, mode=mode)

    assert given == []  # the form isn't even opened
    assert app.tracker.application(uid) is None
    assert app.tracker.job(uid)["stage"] == "prepared"  # waiting for the Candidate's approval
    assert app.letters.state(uid) == "draft"


def test_a_dry_run_fills_the_form_with_the_draft(app, sample_jobs, monkeypatch):
    uid = _drafted(app, sample_jobs)
    given = _browser(monkeypatch)

    app.apply(uid, mode="dry_run")

    assert given == [app.tracker.job(uid)["cover_letter"]] and given[0]
    assert app.letters.state(uid) == "draft"  # a preview approves nothing


def test_once_approved_the_letter_is_sent(app, sample_jobs, monkeypatch):
    uid = _drafted(app, sample_jobs)
    given = _browser(monkeypatch)
    app.apply(uid, mode="assisted")
    app.letters.approve(uid)

    app.apply(uid, mode="assisted")

    assert given == [app.tracker.job(uid)["cover_letter"]] and given[0]
    assert app.tracker.application(uid)["submission_status"] == "Submitted"


@pytest.mark.parametrize("mode", ["assisted", "auto"])
def test_a_run_leaves_a_previewed_job_with_a_draft_out_until_the_letter_is_approved(app, sample_jobs, monkeypatch,
                                                                                   mode):
    uid = _drafted(app, sample_jobs)
    _browser(monkeypatch)
    app.apply(uid, mode="dry_run")  # previewed with the draft

    assert uid not in [j["uid"] for j in app.apply_queue(mode)]
    app.letters.approve(uid)
    assert uid in [j["uid"] for j in app.apply_queue(mode)]


def test_a_dropped_letter_the_form_turns_out_to_require_is_written_again_as_a_draft(app, sample_jobs, monkeypatch):
    uid = _drafted(app, sample_jobs)
    app.letters.drop(uid)

    def fill(job, ctx, mode, settings, headless=True):  # the form asks for a letter
        if ctx.cover_path is None:
            return ApplyResult("blocked", "1 question(s) need your answer",
                               blocks=[{"question": "Cover letter", "reason": "cover letter required but none generated"}])
        return ApplyResult("submitted", "confirmation observed: thank you page", confirmation="thank you page")

    monkeypatch.setattr(engine, "apply_to_job", fill)

    app.apply(uid, mode="assisted")

    assert app.letters.state(uid) == "draft" and app.tracker.application(uid) is None
    with pytest.raises(Refused, match="requires a Cover letter"):
        app.letters.drop(uid)
    app.prepare(uid, check_live=False)  # prepared again: the form still requires one
    with pytest.raises(Refused, match="requires a Cover letter"):
        app.letters.drop(uid)


def test_a_required_letter_that_couldnt_be_written_can_be_written_again(app, sample_jobs):
    uid = _tracked(app, sample_jobs)
    app.prepare(uid, check_live=False, form_requires_cover=True)  # no AI: Blocked
    app.llm = FakeAI(LETTER)

    app.letters.rewrite(uid)

    assert app.letters.state(uid) == "draft"
    assert app.tracker.job(uid)["stage"] == "qualified"  # the next Run prepares it again
    app.llm = FakeAI(REWRITTEN)
    app.prepare(uid, check_live=False)
    assert app.letters.state(uid) == "draft" and LETTER["tie"] in app.letters.text(uid)  # keeping this draft


def test_a_letter_cant_change_once_the_application_is_sent_or_the_job_closed(app, sample_jobs):
    uid = _drafted(app, sample_jobs)
    app.actions.confirm_submission(uid, "I applied myself on their site")
    closed = _tracked(app, sample_jobs, "PayLatam")
    app.letters.rewrite(closed)  # a letter after all
    app.actions.dismiss(closed)

    for job in (uid, closed):
        for change in (app.letters.approve, app.letters.drop, app.letters.rewrite):
            with pytest.raises(Refused, match="can't change any more"):
                change(job)


# ------------------------------------------------- the same operations from the terminal
def test_the_cli_shows_approves_rewrites_and_drops_a_letter(app, sample_jobs, monkeypatch):
    uid = _drafted(app, sample_jobs)
    job = uid[:8]  # the id prefix `gmj jobs` shows

    shown = gmj_in_process("cover-letter", "show", job)
    assert shown.exit_code == 0, shown.output
    assert "Draft" in shown.output and LETTER["tie"] in shown.output
    assert "Cover letter: Draft: waiting for your approval" in gmj_in_process("show", job).output

    assert gmj_in_process("cover-letter", "approve", job).exit_code == 0
    assert app.letters.state(uid) == "approved"

    monkeypatch.setattr(pipeline, "LLM", lambda settings: FakeAI(REWRITTEN))  # the AI the command starts with
    rewritten = gmj_in_process("cover-letter", "rewrite", job, "--guidance", "End on the payouts platform.")
    assert rewritten.exit_code == 0, rewritten.output
    assert app.letters.state(uid) == "draft" and REWRITTEN["tie"] in app.letters.text(uid)

    assert gmj_in_process("cover-letter", "drop", job).exit_code == 0
    assert app.letters.state(uid) == "dropped"


def test_the_cli_says_why_a_change_is_refused(app, sample_jobs):
    uid = _drafted(app, sample_jobs, form_requires_cover=True)

    dropped = gmj_in_process("cover-letter", "drop", uid[:8])

    assert dropped.exit_code == 1
    assert "The application form requires a Cover letter, so it can't be dropped" in dropped.output
    assert app.letters.state(uid) == "draft"


# ------------------------------------------------- the same operations from the card (Seam 2: the board's interface)
def _token(board) -> str:
    """The per-launch token embedded in the served page."""
    return re.search(r'<meta name="board-token" content="([^"]+)">', board.get("/").text).group(1)


def _change(board, change: str, company: str = "Acme AI", **body):
    """A change to the Cover letter on this company's card, as the page sends it."""
    return board.http.post(f"/api/cover-letter/{change}", json={"card": board.card(company)[1]["key"], **body},
                           headers={"Origin": board.server.url.rstrip("/"), "X-Board-Token": _token(board)})


def _letter_shown(board, company: str = "Acme AI") -> dict:
    """The Cover letter part of what opening this company's card shows."""
    response = board.get(f"/api/cards/{board.card(company)[1]['key']}")
    assert response.status_code == 200, response.text
    return response.json()["cover_letter"]


def test_a_letter_sent_before_letters_needed_approval_reads_as_sent_never_as_a_draft(app, sample_jobs, workspace):
    uid = _drafted(app, sample_jobs)
    app.tracker.record_application(uid, submission_status="Submitted", current_status="Applied",
                                   cover_letter=Path(app.tracker.job(uid)["cover_letter"]).name,
                                   application_date=date.today().isoformat())
    app.tracker.update_job(uid, stage="applied")
    app.tracker.conn.close()
    old = sqlite3.connect(workspace / "data" / "tracker.db")  # the tracker as it was before letters needed approval
    for column in ("cover_letter_state", "cover_letter_required"):
        old.execute(f"ALTER TABLE jobs DROP COLUMN {column}")
    old.commit()
    old.close()

    shown = gmj_in_process("show", uid[:8])
    with serving(workspace) as board:
        column, letter = board.card("Acme AI")[0], _letter_shown(board)

    assert shown.exit_code == 0, shown.output
    assert "Cover letter: Sent with the application" in shown.output and "Draft" not in shown.output
    assert (column, letter["state"], letter["can"]) == ("Submitted", "Sent with the application", [])


@pytest.mark.parametrize("stage", ["qualified", "review", "prepared", "blocked"])
def test_a_job_with_a_draft_letter_waits_in_needs_you_whatever_its_stage(app, sample_jobs, board, stage):
    uid = _drafted(app, sample_jobs)
    app.tracker.update_job(uid, stage=stage, notes="")

    column, card = board.card("Acme AI")

    assert (column, card["reason"]) == ("Needs you", "Approve the Cover letter")


def test_after_a_required_letter_is_rewritten_the_job_waits_in_needs_you_for_its_approval(app, sample_jobs, board):
    uid = _tracked(app, sample_jobs)
    app.prepare(uid, check_live=False, form_requires_cover=True)  # no AI: Blocked, its required letter missing
    app.llm = FakeAI(LETTER)

    app.letters.rewrite(uid)

    column, card = board.card("Acme AI")
    assert (column, card["reason"]) == ("Needs you", "Approve the Cover letter")
    assert card["in_column"] == "In this column for less than an hour"
    opened = board.get(f"/api/cards/{card['key']}").json()
    assert opened["timeline"][-1]["what"] == "The required Cover letter is written: it waits for your approval"
    app.letters.approve(uid)
    assert board.card("Acme AI")[0] == "Qualified"  # the next Run applies with it


def test_approving_the_letter_from_the_card_makes_the_job_ready(app, sample_jobs, board, monkeypatch):
    uid = _drafted(app, sample_jobs)
    _browser(monkeypatch)
    app.apply(uid, mode="dry_run")  # previewed with the draft
    assert board.card("Acme AI")[0] == "Needs you"
    assert board.card("Acme AI")[1]["reason"] == "Approve the Cover letter"

    response = _change(board, "approve")

    assert response.status_code == 200, response.text
    assert board.card("Acme AI")[0] == "Ready"
    assert response.json()["detail"]["cover_letter"]["state"] == "Approved: this letter is sent with the application"
    assert response.json()["detail"]["timeline"][-1]["what"] == "You approved the Cover letter"


def test_the_card_shows_the_draft_to_read_and_what_can_be_done_with_it(app, sample_jobs, board):
    _drafted(app, sample_jobs)

    letter = _letter_shown(board)

    assert letter["state"] == "Draft: waiting for your approval (only an approved letter is ever sent)"
    assert LETTER["opening"] in letter["text"] and LETTER["tie"] in letter["text"]
    assert letter["can"] == ["approve", "rewrite", "drop"]


def test_the_card_offers_no_drop_when_the_form_requires_a_letter(app, sample_jobs, board):
    _drafted(app, sample_jobs, form_requires_cover=True)

    letter = _letter_shown(board)

    assert letter["can"] == ["approve", "rewrite"]
    assert letter["required"] == "The application form requires a Cover letter, so it can't be dropped"


def test_dropping_from_the_card_is_refused_when_the_form_requires_a_letter(app, sample_jobs, board):
    uid = _drafted(app, sample_jobs, form_requires_cover=True)

    response = _change(board, "drop")

    assert response.status_code == 409
    assert response.json()["error"].startswith("The application form requires a Cover letter, so it can't be dropped")
    assert app.letters.state(uid) == "draft"


def test_dropping_from_the_card_makes_a_previewed_job_ready_without_a_letter(app, sample_jobs, board, monkeypatch):
    uid = _drafted(app, sample_jobs)
    _browser(monkeypatch)
    app.apply(uid, mode="dry_run")

    response = _change(board, "drop")

    assert response.status_code == 200, response.text
    assert board.card("Acme AI")[0] == "Ready"
    assert response.json()["detail"]["cover_letter"] == {
        "state": "Dropped: this Job is applied to without a Cover letter", "can": ["rewrite"]}


def test_a_rewrite_from_the_card_goes_through_the_ai_and_the_fabrication_guard(app, sample_jobs, board):
    uid = _drafted(app, sample_jobs)
    board.server.ai = ai = FakeAI(REWRITTEN)  # the AI the board's changes use

    response = _change(board, "rewrite", guidance="End on the payouts platform.")

    assert response.status_code == 200, response.text
    assert REWRITTEN["tie"] in response.json()["detail"]["cover_letter"]["text"]
    assert "End on the payouts platform." in ai.sent[0]
    assert response.json()["detail"]["timeline"][-1]["what"] == (
        'The Cover letter was rewritten as you asked: "End on the payouts platform."')

    fabricated = dict(LETTER, career="I grew revenue 300% at a SaaS unicorn.")
    board.server.ai = FakeAI([fabricated, fabricated])
    refused = _change(board, "rewrite", guidance="Say I grew revenue 300%.")

    assert refused.status_code == 409
    assert "Fact bank" in refused.json()["error"] and "unchanged" in refused.json()["error"]
    assert REWRITTEN["tie"] in app.letters.text(uid) and app.letters.state(uid) == "draft"


def test_a_change_to_the_letter_from_another_page_is_refused(app, sample_jobs, board):
    uid = _drafted(app, sample_jobs)
    card = {"card": board.card("Acme AI")[1]["key"]}

    no_token = board.http.post("/api/cover-letter/approve", json=card, headers={"Origin": board.server.url.rstrip("/")})
    elsewhere = board.http.post("/api/cover-letter/approve", json=card,
                                headers={"Origin": "http://evil.example", "X-Board-Token": _token(board)})

    assert (no_token.status_code, elsewhere.status_code) == (403, 403)
    assert app.letters.state(uid) == "draft"


def test_a_change_to_a_card_no_longer_tracked_says_so(app, sample_jobs, board):
    _drafted(app, sample_jobs)

    response = board.http.post("/api/cover-letter/approve", json={"card": "0123456789abcdef"},
                               headers={"Origin": board.server.url.rstrip("/"), "X-Board-Token": _token(board)})

    assert response.status_code == 404
    assert response.json() == {"error": "This Job isn't on the board any more. Reload the board."}


def test_the_page_offers_the_letter_in_the_glossarys_words(board):
    page = board.get("/").text

    for words in ("/api/cover-letter/", "Cover letter", "Approve the Cover letter", "Ask for a rewrite",
                  "What to change", "Drop it: apply without a Cover letter"):
        assert words in page, words
