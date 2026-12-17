"""Pending questions on the card: a Blocked Job's questions listed in its detail and answered in place, with the
choice to reuse an answer on other applications, sensitive questions marked and never pre-filled, and the Job back in
Qualified once its last question is answered.
Seam 2: the board's JSON interface, in-process, against a throwaway workspace with the fictional example candidate."""
import json
import re
import shutil

from give_me_jobs.apply import engine
from give_me_jobs.apply.engine import ApplyResult
from give_me_jobs.textutil import fold
from helpers import gmj_in_process, job_of, reloaded, remembered, serving

NOT_ANSWERED = " — not answered in application_answers.yaml"  # how the apply step ends a reason it had no answer for
NOTICE = ("What is your notice period?", "text", [], "notice period" + NOT_ANSWERED)
AUTHORIZED = ("Are you legally authorized to work in Brazil?", "radio", ["Select...", "Yes", "No"],
              "work authorization (Brazil)" + NOT_ANSWERED)
SALARY = ("What are your salary expectations?", "text", [], "salary expectation" + NOT_ANSWERED)
WHY_US = ("Why do you want to work at Acme AI?", "textarea", [], "open question needs your answer")


def _blocked(app, sample_jobs, company: str, *questions) -> str:
    """This company's sample Job, evaluated, then Blocked on these form questions as the apply step records them
    ((question, field type, options, reason) each); its uid."""
    app.ingest([j for j in sample_jobs if j.company == company])
    app.evaluate()
    uid = job_of(app, company)["uid"]
    for question, field_type, options, reason in questions:
        app.tracker.add_question(uid, question, field_type, options, reason)
    app.tracker.update_job(uid, stage="blocked", notes=f"{len(questions)} question(s) need your answer")
    return uid


def _questions(board, company: str = "Acme AI") -> list[dict]:
    """The Pending questions opening this company's card shows."""
    response = board.get(f"/api/cards/{board.card(company)[1]['key']}")
    assert response.status_code == 200, response.text
    return response.json()["questions"]


def test_a_blocked_jobs_detail_lists_its_pending_questions(app, sample_jobs, board):
    _blocked(app, sample_jobs, "Acme AI", NOTICE, AUTHORIZED, WHY_US)

    questions = _questions(board)

    assert [{k: v for k, v in q.items() if k != "key"} for q in questions] == [
        {"question": "What is your notice period?", "why": "Notice period: not in your Application answers yet",
         "sensitive": False, "options": []},
        {"question": "Are you legally authorized to work in Brazil?",
         "why": "Work authorization (Brazil): not in your Application answers yet", "sensitive": True,
         "options": ["Yes", "No"]},  # the form's "Select..." is no answer
        {"question": "Why do you want to work at Acme AI?", "why": "An open question only you can answer",
         "sensitive": False, "options": []}]
    ids = [str(q["id"]) for q in app.tracker.open_questions()]
    assert all(re.fullmatch(r"[0-9a-f]{16}", q["key"]) and q["key"] not in ids for q in questions)
    assert len({q["key"] for q in questions}) == 3


def _answer(board, question: str, answer, reuse: bool = False, company: str = "Acme AI"):
    """The Candidate's answer to one of this company's Pending questions, sent from its card as the page sends it."""
    card = board.card(company)[1]["key"]
    key = next(q["key"] for q in _questions(board, company) if q["question"] == question)
    return board.http.post("/api/questions/answer", json={"card": card, "question": key, "answer": answer,
                                                          "reuse": reuse},
                           headers={"Origin": board.server.url.rstrip("/"), "X-Board-Token": board.token()})


def _cli_answer(company: str, question: str, answer: str, *options: str) -> None:
    """The same answer given in the terminal: the question's number read from `gmj pending`, then `gmj answer`."""
    listed = gmj_in_process("pending").output
    qid = re.search(rf"\[(\d+)\] {re.escape(company)}: {re.escape(question)}", listed).group(1)
    assert gmj_in_process("answer", qid, answer, *options).exit_code == 0


def _answered(app, uid: str) -> tuple:
    """What answering left on a Job: its answers, its stage, and the timeline events answering recorded."""
    events = [(e["kind"], e["detail"]) for e in app.tracker.timeline(uid) if e["kind"] in ("answered", "unblocked")]
    return app.tracker.answered(uid), app.tracker.job(uid)["stage"], events


def test_answering_on_the_card_equals_answering_with_gmj_answer_including_reuse(app, sample_jobs, board):
    acme = _blocked(app, sample_jobs, "Acme AI", NOTICE, WHY_US)
    pay = _blocked(app, sample_jobs, "PayLatam", NOTICE, WHY_US)

    assert _answer(board, NOTICE[0], "30 days", reuse=True).status_code == 200
    assert _answer(board, WHY_US[0], "I build AI platform products").status_code == 200
    reused_by_the_board = remembered(app.s.root)
    _cli_answer("PayLatam", NOTICE[0], "30 days", "--remember")
    _cli_answer("PayLatam", WHY_US[0], "I build AI platform products")

    assert reused_by_the_board == {"What is your notice period?": "30 days"}  # only the answer chosen for reuse
    assert remembered(app.s.root) == reused_by_the_board
    assert _answered(app, acme) == _answered(app, pay) == (
        {"What is your notice period?": "30 days", "Why do you want to work at Acme AI?": "I build AI platform products"},
        "qualified",
        [("answered", "What is your notice period?"), ("answered", "Why do you want to work at Acme AI?"),
         ("unblocked", "every Pending question answered")])
    assert "no open questions" in gmj_in_process("pending").output


YEARS = ("How many years of product management experience do you have?", "text", [],
         "years of experience in product" + NOT_ANSWERED)


def _years_answer(workspace):
    import yaml
    return yaml.safe_load((workspace / "profile" / "application_answers.yaml").read_text(encoding="utf-8"))[
        "identity"]["years_pm_experience"]


def test_years_in_product_given_on_a_pending_question_become_the_application_answer_the_knockout_check_reads(
        app, sample_jobs, board, workspace):
    uid = _blocked(app, sample_jobs, "Acme AI", YEARS)
    assert _questions(board)[0]["why"] == "Years of experience in product: not in your Application answers yet"

    response = _answer(board, YEARS[0], "8+ years")  # not chosen for reuse: years in product belong to the Candidate

    assert response.status_code == 200, response.text
    assert _years_answer(workspace) == 8  # what the minimum-years Knockout check reads, and forms after it
    assert YEARS[0] not in remembered(workspace)  # not kept word for word: forms state the same number as the check
    assert app.tracker.job(uid)["stage"] == "qualified"


def test_years_in_product_that_arent_a_whole_number_are_refused_and_nothing_is_saved(app, sample_jobs, board,
                                                                                    workspace):
    uid = _blocked(app, sample_jobs, "Acme AI", YEARS)
    before = (_answered(app, uid), remembered(workspace), _years_answer(workspace))

    response = _answer(board, YEARS[0], "a lot", reuse=True)

    assert response.status_code == 400
    assert "whole number of years" in response.json()["error"]
    assert (_answered(app, uid), remembered(workspace), _years_answer(workspace)) == before


def test_answering_the_last_open_question_returns_the_job_to_qualified(app, sample_jobs, board):
    _blocked(app, sample_jobs, "Acme AI", NOTICE, WHY_US)

    first = _answer(board, NOTICE[0], "30 days")
    assert first.status_code == 200, first.text
    assert first.json()["unblocked"] is False
    assert [q["question"] for q in first.json()["detail"]["questions"]] == [WHY_US[0]]
    column, card = board.card("Acme AI")
    assert (column, card["reason"]) == ("Needs you", "Answer 1 Pending question")

    last = _answer(board, WHY_US[0], "I build AI platform products")

    assert last.status_code == 200, last.text
    assert last.json()["unblocked"] is True
    assert last.json()["detail"]["questions"] == []
    assert last.json()["detail"]["timeline"][-1]["what"] == "Every Pending question answered: back to Qualified"
    assert board.card("Acme AI")[0] == "Qualified"


SENSITIVE = [  # questions only the Candidate decides, as forms ask them, with the answer the Candidate gave
    (SALARY, "BRL 25,000 a month"), (AUTHORIZED, "Yes"),
    (("Are you willing to relocate to Lisbon?", "radio", ["Yes", "No"], "relocation" + NOT_ANSWERED), "No"),
    (("What is your nationality?", "text", [], "nationality" + NOT_ANSWERED), "Brazilian"),
    (("Will you now or in the future require visa sponsorship?", "radio", ["Yes", "No"],
      "visa sponsorship" + NOT_ANSWERED), "No"),
    (("Have you ever been convicted of a criminal offence?", "radio", ["Yes", "No"],
      "background/criminal declaration"), "No"),
]


def test_sensitive_questions_are_flagged_and_never_pre_filled(app, sample_jobs, board):
    asked = [NOTICE] + [question for question, _ in SENSITIVE]
    _blocked(app, sample_jobs, "Acme AI", *asked)
    _blocked(app, sample_jobs, "PayLatam", *asked)
    for (question, *_), given in [(NOTICE, "30 days"), *SENSITIVE]:  # answered on Acme AI, each chosen for reuse
        assert _answer(board, question, given, reuse=True).status_code == 200

    shown = {q["question"]: q for q in _questions(board, "PayLatam")}

    assert (shown[NOTICE[0]]["sensitive"], shown[NOTICE[0]]["suggested"]) == (False, "30 days")
    for (question, *_), _given in SENSITIVE:
        assert shown[question]["sensitive"] is True, question
        assert "suggested" not in shown[question], question  # the Candidate decides it again, deliberately


def _save_answers(board, approved: dict) -> None:
    """Answers to specific questions saved on the Preferences page, as the page sends them."""
    rows = [{"question": q, "answer": a} for q, a in approved.items()]
    saved = board.http.post("/api/preferences", json={"changes": {"answers": {"approved_answers": rows}}},
                            headers={"Origin": board.server.url.rstrip("/"), "X-Board-Token": board.token()})
    assert saved.status_code == 200, saved.text


OLD_QUESTION = ("Do you have experience with Pix?", "text", [], "open question needs your answer")


def test_an_answer_kept_for_reuse_is_one_of_your_application_answers(app, sample_jobs, board, workspace):
    _blocked(app, sample_jobs, "Acme AI", NOTICE)

    assert _answer(board, NOTICE[0], "30 days", reuse=True).status_code == 200

    assert remembered(workspace) == {NOTICE[0]: "30 days"}  # on the Preferences page, with every other answer
    assert not (workspace / "data" / "approved_answers.json").exists()


def test_an_answer_changed_on_the_preferences_page_is_the_one_every_form_gets(app, sample_jobs, board, workspace,
                                                                            monkeypatch):
    old = {NOTICE[0]: "30 days", OLD_QUESTION[0]: "Yes, I launched instant payouts over Pix"}
    (workspace / "data" / "approved_answers.json").write_text(json.dumps(old), encoding="utf-8")  # kept before
    _save_answers(board, {NOTICE[0]: "60 days"})
    _blocked(app, sample_jobs, "Acme AI", NOTICE, OLD_QUESTION)
    given = []
    monkeypatch.setattr(engine, "apply_to_job", lambda job, ctx, *a, **k: given.append(ctx.approved) or
                        ApplyResult("prepared", "form filled, not submitted (dry run)"))

    suggested = {q["question"]: q.get("suggested") for q in _questions(board)}
    reloaded(workspace).apply(job_of(app, "Acme AI")["uid"], mode="dry_run")

    assert suggested == {NOTICE[0]: "60 days", OLD_QUESTION[0]: old[OLD_QUESTION[0]]}  # yours first, the old below
    assert given[0][fold(NOTICE[0])] == "60 days" and given[0][fold(OLD_QUESTION[0])] == old[OLD_QUESTION[0]]


def test_remembering_an_answer_is_refused_while_the_answers_file_is_the_example_candidates(app, sample_jobs,
                                                                                         workspace):
    shutil.copytree(workspace / "profile", workspace / "profile.example")
    (workspace / "config" / "settings.local.yaml").write_text(
        "paths:\n  answers: profile.example/application_answers.yaml\n", encoding="utf-8")
    example = (workspace / "profile.example" / "application_answers.yaml").read_bytes()
    _blocked(app, sample_jobs, "Acme AI", NOTICE, WHY_US)

    with serving(workspace) as board:
        refused = _answer(board, NOTICE[0], "30 days", reuse=True)
        still = [q["question"] for q in _questions(board)]
    listed = gmj_in_process("pending").output
    qid = re.search(rf"\[(\d+)\] Acme AI: {re.escape(WHY_US[0])}", listed).group(1)
    by_cli = gmj_in_process("answer", qid, "I build AI platform products", "--remember")

    assert refused.status_code == 400 and "fictional example candidate" in refused.json()["error"]
    assert by_cli.exit_code == 1 and "fictional example candidate" in by_cli.output
    assert "paths." not in refused.json()["error"] and "profile.example" in refused.json()["error"]
    assert still == [NOTICE[0], WHY_US[0]]  # nothing was answered
    assert (workspace / "profile.example" / "application_answers.yaml").read_bytes() == example
    assert gmj_in_process("pending").output == listed


WHY = {  # why the apply step left a question to the Candidate, as it records it -> as the card says it
    "mandatory privacy consent (enable consents.accept_privacy_policy_to_apply)":
        "A required privacy consent: your Application answers don't say whether you accept it",
    "legal attestation": "A legal attestation: only you can make it",
    "mandatory demographic question": "A required personal question (such as gender or ethnicity) with no way to "
                                      "decline",
    "background/criminal declaration": "A background or criminal-history declaration: only you can make it",
    "work authorization for a country other than Brazil": "Work authorization for a country other than Brazil",
    "no option matches 'Fluent'": "None of the form's choices matches your answer (Fluent)",
    "unrecognised required question": "A required question the agent doesn't recognise",
    "cover letter required but none generated": "The form requires a Cover letter, and none was written",
    "unknown file upload 'Portfolio'": "The form asks for a file the agent doesn't know (Portfolio)",
    "role/company not confirmed on page": "The application page didn't show this Job's title: check it's the "
                                          "right page",
    "no fields found": "The application page showed no form the agent could fill",
    "visa sponsorship" + NOT_ANSWERED: "Visa sponsorship: not in your Application answers yet",
    "something the agent will say one day": "Needs your answer",  # never the stored words themselves
}


def test_why_each_question_waits_on_the_candidate_is_said_in_plain_words(app, sample_jobs, board):
    _blocked(app, sample_jobs, "Acme AI", *[(f"Question {i}?", "text", [], r) for i, r in enumerate(WHY)])

    assert [q["why"] for q in _questions(board)] == list(WHY.values())


def test_an_answer_the_board_cant_take_is_refused_in_plain_words_and_saved_nowhere(app, sample_jobs, board):
    uid = _blocked(app, sample_jobs, "Acme AI", NOTICE, WHY_US)
    card = board.card("Acme AI")[1]["key"]
    stale = next(q["key"] for q in _questions(board) if q["question"] == NOTICE[0])  # the page, opened earlier
    assert _answer(board, NOTICE[0], "30 days").status_code == 200
    before = (_answered(app, uid), remembered(app.s.root))

    blank = _answer(board, WHY_US[0], "   ", reuse=True)
    again = board.http.post("/api/questions/answer", json={"card": card, "question": stale, "answer": "60 days"},
                            headers={"Origin": board.server.url.rstrip("/"), "X-Board-Token": board.token()})
    no_token = board.http.post("/api/questions/answer", json={"card": card, "question": stale, "answer": "60 days"},
                               headers={"Origin": board.server.url.rstrip("/")})

    assert (blank.status_code, blank.json()) == (400, {"error": "An answer can't be empty."})
    assert (again.status_code, again.json()) == (
        400, {"error": "This question is already answered, or no longer open. Reload the board."})
    assert no_token.status_code == 403
    assert (_answered(app, uid), remembered(app.s.root)) == before
    assert board.card("Acme AI")[1]["reason"] == "Answer 1 Pending question"
