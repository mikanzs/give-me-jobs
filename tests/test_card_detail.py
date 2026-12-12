"""Card detail: what opening a card shows (the Eligibility verdict with the posting's words, the full Fit breakdown,
the timeline, the links, the files), and how its files are served without ever reaching beyond them.
Seam 2: the board's JSON interface, in-process, against a throwaway workspace with the fictional example candidate."""
import http.client
import os
import re
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from give_me_jobs import db
from give_me_jobs.apply import engine
from give_me_jobs.apply.engine import ApplyResult
from helpers import day_words, job_of, texts, tracked


def _opened(board, company: str = "Acme AI"):
    """The response to opening this company's card, as the page opens it."""
    return board.get(f"/api/cards/{board.card(company)[1]['key']}")


def _detail(board, company: str = "Acme AI") -> dict:
    """What opening this company's card shows."""
    response = _opened(board, company)
    assert response.status_code == 200, response.text
    return response.json()


def test_the_detail_shows_the_eligibility_verdict_with_the_postings_own_words(app, sample_jobs, board):
    tracked(app, sample_jobs)

    detail = _detail(board)

    assert (detail["company"], detail["title"]) == ("Acme AI", "Senior Product Manager, AI Platform")
    assert detail["eligibility"] == {
        "verdict": "Hires where you live",
        "evidence": ["Location on the posting: Remote - LATAM",
                     "The posting says: …(Series B).  We are a remote-first, distributed team and we hire across "
                     "Latin America, including Brazil, through our employer of record.…"],
        "tags": [{"tag": "International", "quoted": 0}, {"tag": "Remote: LATAM", "quoted": 0}]}  # 06: quoted once


def test_the_detail_lists_by_name_every_strength_and_lacking_item_its_card_counts(app, sample_jobs, board):
    tracked(app, sample_jobs)  # board-design 06: "N more in the detail" counts items the detail names

    card, fit = board.card("Acme AI")[1], _detail(board)["fit"]

    assert ([s["text"] for s in fit["strengths"]], fit["lacking"]) == (card["strengths"], card["lacking"])
    assert (len(fit["strengths"]), len(fit["lacking"])) == (3, 2)


def test_an_ai_scored_job_says_ai_scoring_with_ai_in_capitals(app, sample_jobs, board):
    from helpers import ACME_RATINGS, ACME_REQUIREMENTS, evaluated
    tracked(app, sample_jobs)
    evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    assert _detail(board)["fit"]["method"] == "AI scoring"


def test_a_card_no_longer_tracked_says_so(app, sample_jobs, board):
    tracked(app, sample_jobs)

    for key in ("0123456789abcdef", board.card("Acme AI")[1]["key"][::-1]):
        response = board.get(f"/api/cards/{key}")
        assert response.status_code == 404
        assert response.json() == {"error": "This Job isn't on the board any more. Reload the board."}


def test_the_detail_shows_the_full_fit_breakdown(app, sample_jobs, board):
    tracked(app, sample_jobs)

    fit = _detail(board)["fit"]

    assert (fit["score"], fit["word"], fit["method"]) == (91, "Excellent", "Rules-based scoring")
    assert [(c["label"], c["points"], c["weight"]) for c in fit["components"]] == [
        ("Product Management responsibilities and ownership", 25, 25),
        ("Experience and seniority alignment", 20, 20),
        ("Technical and domain alignment", 18.5, 20),
        ("AI, data, and software product relevance", 13.9, 15),
        ("Company, product, and strategic alignment", 4, 10),
        ("Language and collaboration requirements", 10, 10)]
    technical = fit["components"][2]
    assert technical["found"] == ["in both the posting and your CV: APIs, Platform, Integrations, Event-driven "
                                  "Architecture, Cloud, Technical Product Management"]
    assert technical["lacking"] == ["required by the posting, not proven by your Fact bank: SaaS"]
    assert fit["lacking"] == [
        "Company, product, and strategic alignment: you haven't set any preferred industries or signals in your "
        "Preferences",
        "Technical and domain alignment: required by the posting, not proven by your Fact bank: SaaS"]
    assert fit["caveats"] == [
        "Rules-based scoring counts keywords from the keyword list in the posting and your CV; it doesn't understand "
        "context the way a person does.",
        "It can't know the recruiter's judgement, who else applied, or whether someone was referred."]


def test_each_fit_strength_shows_the_postings_words_next_to_the_fact_bank_bullet_proving_it(app, sample_jobs, board):
    tracked(app, sample_jobs)

    strengths = _detail(board)["fit"]["strengths"]

    assert [s["text"].split(":")[0] for s in strengths] == [
        "Product Management responsibilities and ownership", "Experience and seniority alignment",
        "Technical and domain alignment"]
    assert strengths[0]["evidence"] == [
        {"posting": "Own the product strategy and roadmap for our AI agent platform, from discovery to launch.",
         "fact_bank": "Ran discovery interviews with 30 merchants per quarter and turned the findings into PRDs, OKRs "
                      "and the quarterly roadmap."},
        {"posting": "Run customer discovery with fintech and banking customers; write PRDs and user stories.",
         "fact_bank": "Ran discovery interviews with 30 merchants per quarter and turned the findings into PRDs, OKRs "
                      "and the quarterly roadmap."},
        {"posting": "Run customer discovery with fintech and banking customers; write PRDs and user stories.",
         "fact_bank": "Managed the backlog and user stories for the onboarding squad in two-week Scrum sprints."}]
    assert strengths[1]["evidence"] == []  # no bullet proves years or titles
    assert strengths[2]["evidence"][0] == {
        "posting": "Work closely with our API and integrations team on our developer platform.",
        "fact_bank": "Led the payouts API platform from pilot to general availability, growing the team from 4 to 11 "
                     "people across engineering, design and data."}


def test_the_fit_gaps_say_which_are_not_in_the_cv_and_which_the_fact_bank_doesnt_prove(app, sample_jobs, board):
    tracked(app, sample_jobs)

    assert _detail(board)["fit"]["gaps"] == [
        {"kind": "Not in your CV", "terms": ["AI Product Management", "Generative AI"]},
        {"kind": "You may have it, but your Fact bank doesn't prove it",
         "terms": ["LLMs", "Cloud", "Fintech", "SaaS", "Product Strategy", "Prioritization", "Go-to-Market", "RAG",
                   "Evals", "Workflow Automation"]}]


def _happened(monkeypatch, **ago) -> datetime:
    """What the agent records from now on happens this long ago (timedelta arguments); that moment."""
    when = (datetime.now() - timedelta(**ago)).replace(microsecond=0)
    monkeypatch.setattr(db, "now_iso", lambda: when.isoformat())
    return when


def _applied(app, uid: str, status: str, detail: str, *screenshots: Path) -> None:
    """The agent's attempt to apply ended this way, recorded as the apply step records it."""
    engine.log_result(app.tracker, app.tracker.job(uid),
                      ApplyResult(status, detail, screenshots=[str(s) for s in screenshots]))


def test_the_detail_shows_everything_that_happened_to_the_job_in_order(app, sample_jobs, board, monkeypatch):
    found = _happened(monkeypatch, days=10)
    uid = tracked(app, sample_jobs)
    _happened(monkeypatch, days=4)
    app.prepare(uid, check_live=False)
    _applied(app, uid, "blocked", "2 question(s) need your answer")
    app.tracker.add_question(uid, "Expected salary?", "text", [], "sensitive: needs your answer")
    app.tracker.add_question(uid, "Notice period?", "text", [], "needs your answer")
    app.tracker.update_job(uid, stage="blocked")
    _happened(monkeypatch, days=3)
    for question in app.tracker.open_questions(uid):
        app.actions.answer(question["id"], "Answered by me")
    _happened(monkeypatch, days=2)
    _applied(app, uid, "pending_verification",
             "submit clicked but no confirmation seen — will be confirmed by email monitor or by you")
    app.tracker.record_application(uid, submission_status="Pending", current_status="Unconfirmed")
    app.tracker.update_job(uid, stage="applied")
    yesterday = _happened(monkeypatch, days=1)
    app.actions.confirm_submission(uid, "application id ACME-7781 in the confirmation email")
    today = _happened(monkeypatch, hours=0)
    app.actions.record_status(uid, "Interview", "first call booked")

    timeline = _detail(board)["timeline"]

    assert [event["what"] for event in timeline] == [
        "Found on Greenhouse",
        "Scored: Fit score 91 (rules-based scoring) · Qualified · Hires where you live",
        "Application materials made: a Tailored CV (light optimisation), no Cover letter",
        "Blocked: 2 Pending questions need your answer",
        'You answered a Pending question: "Expected salary?"',
        'You answered a Pending question: "Notice period?"',
        "Every Pending question answered: back to Qualified",
        "Sent, but no confirmation was seen: Unconfirmed until an email or you confirm it",
        "Submitted, confirmed by you: application id ACME-7781 in the confirmation email",
        "No Response yet",
        "Response: Interview (first call booked)"]
    assert timeline[-3]["when"] == f"yesterday at {yesterday:%H:%M}"
    assert timeline[-1]["when"] == f"today at {today:%H:%M}"
    assert timeline[0]["when"] == f"{day_words(found)} at {found:%H:%M}"


def test_the_detail_links_to_the_posting_and_the_application_page(app, sample_jobs, board):
    tracked(app, sample_jobs)

    assert _detail(board)["links"] == [
        {"label": "The posting", "url": "https://boards.greenhouse.io/acmeai/jobs/1001"},
        {"label": "The application page",
         "url": "https://boards.greenhouse.io/embed/job_app?for=acmeai&token=1001"}]


def test_a_link_that_isnt_a_web_address_is_never_offered(app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    app.tracker.update_job(uid, url="javascript:alert(document.cookie)", apply_url="file:///C:/Windows/win.ini")

    assert _detail(board)["links"] == []


PNG = b"\x89PNG\r\n\x1a\n" + b"a screenshot"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _screenshot(workspace: Path, uid: str, what: str) -> Path:
    """A screenshot the apply step took, named as it names them."""
    shots = workspace / "data" / "screenshots"
    shots.mkdir(exist_ok=True)
    path = shots / f"AcmeAI_{uid[:8]}_2026-11-25T100000_{what}.png"
    path.write_bytes(PNG + what.encode())
    return path


def _with_files(app, workspace: Path, uid: str) -> dict[str, Path]:
    """The Job prepared (a Tailored CV), with a Cover letter and two screenshots from applying; each file by what
    the detail calls it."""
    app.prepare(uid, check_live=False)
    cv = Path(app.tracker.job(uid)["cv_version"])
    letter = cv.with_name("AcmeAI_SeniorProductManagerAIPlatform_CoverLetter_2026-11-25.docx")
    letter.write_bytes(b"PK a cover letter")
    app.tracker.update_job(uid, cover_letter=str(letter))
    filled, confirmation = _screenshot(workspace, uid, "filled"), _screenshot(workspace, uid, "confirmation")
    _applied(app, uid, "prepared", "form filled, not submitted (dry run)", filled)
    _applied(app, uid, "submitted", "confirmation observed: 'Thank you for applying'", confirmation)
    return {"Tailored CV": cv, "Cover letter": letter, "Screenshot: the filled form": filled,
            "Screenshot: the confirmation page": confirmation}


def test_the_tailored_cv_the_cover_letter_and_the_screenshots_open_from_the_card(app, sample_jobs, board, workspace):
    uid = tracked(app, sample_jobs)
    made = _with_files(app, workspace, uid)

    files = _detail(board)["files"]

    assert [f["label"] for f in files] == list(made)
    opened = {f["label"]: board.get(f["open"]) for f in files}
    for label, response in opened.items():
        assert (response.status_code, response.content) == (200, made[label].read_bytes()), label
    for document in ("Tailored CV", "Cover letter"):  # opened in the Candidate's own word processor
        assert opened[document].headers["Content-Type"] == DOCX
        assert opened[document].headers["Content-Disposition"].startswith("attachment;")
        assert made[document].name in opened[document].headers["Content-Disposition"]
    for picture in ("Screenshot: the filled form", "Screenshot: the confirmation page"):  # shown in the browser
        assert opened[picture].headers["Content-Type"] == "image/png"
        assert "attachment" not in opened[picture].headers.get("Content-Disposition", "")
    assert files[2]["when"].startswith("today at ")


SHARED_DEFAULTS = "apply_threshold"  # words in config/settings.yaml: a response holding them served the file


def _raw(board, path: str, **headers) -> tuple[int, bytes]:
    """A GET sent exactly as written (no client tidies the path first): its status and body."""
    conn = http.client.HTTPConnection("127.0.0.1", board.server.port, timeout=10)
    try:
        conn.putrequest("GET", path, skip_host=True, skip_accept_encoding=True)
        conn.putheader("Host", f"127.0.0.1:{board.server.port}")
        for name, value in headers.items():
            conn.putheader(name, value)
        conn.endheaders()
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def test_a_path_in_place_of_a_file_key_is_refused(app, sample_jobs, board, workspace):
    uid = tracked(app, sample_jobs)
    made = _with_files(app, workspace, uid)
    key = board.card("Acme AI")[1]["key"]
    opened = _detail(board)["files"][0]["open"]
    attempts = [
        f"/api/cards/{key}/files/../../config/settings.yaml",
        f"/api/cards/{key}/files/..%2F..%2Fconfig%2Fsettings.yaml",
        f"/api/cards/{key}/files/%2e%2e%5c%2e%2e%5cconfig%5csettings.yaml",
        f"/api/cards/{key}/files/..\\..\\config\\settings.yaml",
        f"/api/cards/{key}/files/{quote(str(workspace / 'config' / 'settings.yaml'))}",
        f"/api/cards/{key}/files/{made['Tailored CV'].name}",
        f"/api/cards/{key}/files//etc/passwd",
        f"/api/cards/../../config/settings.yaml",
        f"{opened}/../../../../config/settings.yaml",
        f"{opened}%00.png",
        f"{opened}?path=../../config/settings.yaml".replace("?", "/"),
        opened.upper(),
    ]

    for attempt in attempts:
        status, body = _raw(board, attempt)
        assert status == 404, (attempt, status)
        assert SHARED_DEFAULTS.encode() not in body and b"PK" not in body, attempt
    assert _raw(board, opened)[0] == 200


def test_a_file_of_another_job_is_refused_on_this_jobs_card(app, sample_jobs, board, workspace):
    uid = tracked(app, sample_jobs)
    _with_files(app, workspace, uid)
    tracked(app, sample_jobs, "PayLatam")
    acme_file = _detail(board)["files"][1]["open"].rsplit("/", 1)[1]
    pay = board.card("PayLatam")[1]["key"]

    for fkey in (acme_file, "0123456789abcdef"):
        response = board.get(f"/api/cards/{pay}/files/{fkey}")
        assert response.status_code == 404
        assert response.json() == {"error": "That file can't be opened from the board."}


def test_a_file_recorded_outside_the_data_folder_is_never_offered_or_served(app, sample_jobs, board, workspace):
    uid = tracked(app, sample_jobs)
    made = _with_files(app, workspace, uid)
    offered = _detail(board)["files"][0]["open"]
    elsewhere = workspace / "elsewhere"
    elsewhere.mkdir()
    outside = shutil.copy(made["Tailored CV"], elsewhere / made["Tailored CV"].name)
    climbing = workspace / "data" / ".." / "elsewhere" / made["Tailored CV"].name  # starts in the data folder

    for recorded in (outside, climbing):
        app.tracker.update_job(uid, cv_version=str(recorded))
        cv = _detail(board)["files"][0]
        assert cv == {"label": "Tailored CV", "note": "Kept outside your data folder, so the board doesn't open it"}
        assert board.get(offered).status_code == 404  # what was offered before isn't recorded on the Job any more


def test_a_file_reached_through_a_link_out_of_the_data_folder_is_refused(app, sample_jobs, board, workspace):
    uid = tracked(app, sample_jobs)
    made = _with_files(app, workspace, uid)
    offered = _detail(board)["files"][0]["open"]
    folder = made["Tailored CV"].parent
    moved = shutil.move(str(folder), str(workspace / "elsewhere"))
    _link_folder(folder, Path(moved))  # the recorded path still reaches the file, now kept outside the data folder
    assert made["Tailored CV"].read_bytes()

    assert board.get(offered).status_code == 404
    assert _detail(board)["files"][0] == {"label": "Tailored CV",
                                          "note": "Kept outside your data folder, so the board doesn't open it"}


def _link_folder(link: Path, target: Path) -> None:
    """`link` becomes a link to the folder `target` (a junction on Windows, which needs no special rights)."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


def test_only_documents_and_pictures_are_served(app, sample_jobs, board, workspace):
    uid = tracked(app, sample_jobs)
    _with_files(app, workspace, uid)
    app.tracker.update_job(uid, cover_letter=str(workspace / "data" / "tracker.db"))

    assert _detail(board)["files"][1] == {"label": "Cover letter",
                                          "note": "Not a document or a picture, so the board doesn't open it"}


def test_the_master_cv_used_as_it_is_is_not_a_tailored_cv_and_is_not_served(app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    app.tracker.update_job(uid, cv_version=str(app.s.path("master_cv")))  # the CV assessment kept it as it is

    assert _detail(board)["files"] == [{"label": "CV", "note": "No Tailored CV: your master CV is used as it is"}]


def test_a_file_no_longer_there_says_so(app, sample_jobs, board, workspace):
    uid = tracked(app, sample_jobs)
    made = _with_files(app, workspace, uid)
    offered = _detail(board)["files"][2]["open"]
    made["Screenshot: the filled form"].unlink()

    shot = _detail(board)["files"][2]
    assert (shot["label"], shot["note"], "open" in shot) == ("Screenshot: the filled form",
                                                            "The file is no longer there", False)
    assert board.get(offered).status_code == 404


def test_a_file_is_never_served_to_another_sites_page(app, sample_jobs, board, workspace):
    uid = tracked(app, sample_jobs)
    _with_files(app, workspace, uid)
    opened = _detail(board)["files"][2]["open"]

    for headers in ({"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"},
                    {"Origin": "https://evil.example"}):
        response = board.get(opened, headers=headers)
        assert response.status_code == 403, headers
        assert "another site" in response.json()["error"]
    for headers in ({"Sec-Fetch-Site": "same-origin"}, {"Sec-Fetch-Site": "none"}, {}):  # the page, the address bar
        assert board.get(opened, headers=headers).status_code == 200, headers


def test_a_job_not_scored_yet_has_no_fit_breakdown(app, sample_jobs, board):
    app.ingest([j for j in sample_jobs if j.company == "Acme AI"])  # found, not scored yet

    detail = _detail(board)

    assert "fit" not in detail
    assert detail["eligibility"] == {"verdict": "Not checked yet", "evidence": [], "tags": [
        {"tag": "International", "evidence": "Location on the posting: Remote - LATAM"},
        {"tag": "Remote: LATAM", "evidence": "Location on the posting: Remote - LATAM"}]}  # the posting says so


CODES = re.compile(  # internal codes, never plain words that happen to share them ("Likely hires where you live")
    r"(?i:\b[a-z]+_[a-z_]+\b"  # snake_case: stage, mode, event, component and status codes, bullet ids
    r"|\bAPP-\d|\bprepared\b|\bheuristic\b|\bPending\b(?! question))"
    r"|\b(?:ELIGIBLE|LIKELY|UNCLEAR|INELIGIBLE|READY|LIGHT_OPTIMIZATION|CUSTOM_CV|MANUAL_REVIEW)\b"
    r"|In Review|Info Requested")


def test_the_detail_carries_no_internal_ids_or_codes(app, sample_jobs, board, workspace):
    app.ingest(sample_jobs)
    app.evaluate()
    acme, pay, gone = (job_of(app, c)["uid"] for c in ("Acme AI", "PayLatam", "DevTools Inc"))
    _with_files(app, workspace, acme)
    _applied(app, acme, "blocked", "2 question(s) need your answer")
    app.tracker.add_question(acme, "Expected salary?", "text", [], "sensitive: needs your answer")
    app.tracker.update_job(acme, stage="blocked")
    app.actions.answer(app.tracker.open_questions(acme)[0]["id"], "Answered by me")
    _applied(app, acme, "pending_verification", "submit clicked but no confirmation seen")
    app.tracker.record_application(acme, submission_status="Pending", current_status="Unconfirmed")
    app.actions.confirm_submission(acme, "application id ACME-7781 in the confirmation email")
    app.actions.record_status(acme, "Info Requested", "they asked for references")
    app.actions.record_status(acme, "In Review")
    app.actions.dismiss(pay)
    app.tracker.event(gone, "closed", "HTTP 404")
    app.tracker.update_job(gone, stage="closed")
    served = board.board()
    keys = [c["key"] for column in served["columns"] for c in column["cards"]] + [
        c["key"] for c in served["hidden"]["cards"]]

    details = [_detail_of(board, key) for key in keys]

    assert len(details) == 11 and any(d.get("fit") for d in details) and any(d["files"] for d in details)
    words = texts([{**d, "links": [link["label"] for link in d["links"]]} for d in details])  # links: the posting's
    assert [t for t in words if CODES.search(t)] == []
    ids = [r["uid"] for r in app.tracker.jobs()] + [a["app_id"] for a in app.tracker.applications()]
    assert [i for i in ids if any(i[:8] in t for t in texts(details))] == []
    assert board.get(f"/api/cards/{acme}").status_code == 404  # a Job's own id never opens its card


def _detail_of(board, key: str) -> dict:
    response = board.get(f"/api/cards/{key}")
    assert response.status_code == 200, response.text
    return response.json()


def test_the_page_opens_a_cards_detail_in_the_glossarys_words(board):
    page = board.get("/").text

    for words in ("/api/cards/", "Eligibility", "In the posting's own words", "Fit score breakdown",
                  "Your Fact bank", "What this score can't know", "Files", "Timeline", "Links"):
        assert words in page, words


# ------------------------------------------------- board-design 09: the Job's route, dated like a statement
def _dated(when: datetime) -> dict:
    """A stop's date as the detail says it: the day, and the time apart."""
    return {"when": day_words(when.date()), "time": f"{when:%H:%M}"}


def test_the_detail_dates_each_stop_of_the_route_from_what_the_tracker_recorded(app, sample_jobs, board, monkeypatch):
    found = _happened(monkeypatch, days=10)
    uid = tracked(app, sample_jobs)
    _happened(monkeypatch, days=4)
    app.prepare(uid, check_live=False)
    blocked = _happened(monkeypatch, days=3)
    _applied(app, uid, "blocked", "2 question(s) need your answer")
    app.tracker.add_question(uid, "Notice period?", "text", [], "needs your answer")
    app.tracker.update_job(uid, stage="blocked")
    _happened(monkeypatch, days=2, hours=12)
    app.actions.answer(app.tracker.open_questions(uid)[0]["id"], "Answered by me")
    sent = _happened(monkeypatch, days=2)
    _applied(app, uid, "pending_verification", "submit clicked but no confirmation seen")
    app.tracker.record_application(uid, submission_status="Pending", current_status="Unconfirmed")
    app.tracker.update_job(uid, stage="applied")
    _happened(monkeypatch, days=1)
    app.actions.confirm_submission(uid, "application id ACME-7781 in the confirmation email")
    replied = _happened(monkeypatch, hours=1)
    app.actions.record_status(uid, "Interview", "first call booked")

    assert _detail(board)["route"] == [
        {"stop": "Found", "state": "passed", **_dated(found)},
        {"stop": "Qualified", "state": "passed", **_dated(found)},
        {"stop": "Ready", "state": "passed", **_dated(blocked)},
        {"stop": "Sent", "state": "passed", **_dated(sent)},
        {"stop": "Reply", "state": "current", **_dated(replied)}]


def test_a_stop_the_job_skipped_or_has_not_reached_has_no_date(app, sample_jobs, board, monkeypatch):
    found = _happened(monkeypatch, days=6)
    uid = tracked(app, sample_jobs)
    submitted = _happened(monkeypatch, days=1)
    app.actions.confirm_submission(uid, "I applied myself on their site")  # straight from Qualified: never Ready

    assert _detail(board)["route"] == [
        {"stop": "Found", "state": "passed", **_dated(found)},
        {"stop": "Qualified", "state": "passed", **_dated(found)},
        {"stop": "Ready", "state": "passed"},
        {"stop": "Sent", "state": "current", **_dated(submitted)},
        {"stop": "Offer", "state": "future"}]


def test_a_job_closed_before_it_was_sent_ends_its_route_on_the_day_it_closed(app, sample_jobs, board, monkeypatch):
    found = _happened(monkeypatch, days=3)
    uid = tracked(app, sample_jobs)
    closed = _happened(monkeypatch, hours=2)
    app.actions.dismiss(uid)

    assert _detail(board)["route"] == [
        {"stop": "Found", "state": "passed", **_dated(found)},
        {"stop": "Closed", "state": "closed", **_dated(closed)}]  # board-design 06: neutral, not yellow


def test_the_detail_says_when_the_posting_was_published_as_its_card_does(app, sample_jobs, board):
    tracked(app, sample_jobs)  # board-design 09: the ticket header's Posted box

    detail = _detail(board)

    assert detail["posted"] == board.card("Acme AI")[1]["posted"]
    assert detail["posted"]["date"].startswith("Posted ")


def test_the_detail_stamps_confirmed_only_where_a_confirmation_was_observed(app, sample_jobs, board):
    uid = tracked(app, sample_jobs)
    _applied(app, uid, "pending_verification", "submit clicked but no confirmation seen")
    app.tracker.record_application(uid, submission_status="Pending", current_status="Unconfirmed")
    app.tracker.update_job(uid, stage="applied")
    assert "confirmed" not in _detail(board)

    app.actions.confirm_submission(uid, "application id ACME-7781 in the confirmation email")

    assert _detail(board)["confirmed"] is True
