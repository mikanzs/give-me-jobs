"""Posting date on cards: each card says when the posting was published on its platform, the date and how long ago,
or "Posting date not given", in the same words as Latest search; and no source invents a posting date.
Seam 2 (the board's JSON interface, in-process) and Seam 1 (the agent core), against a throwaway workspace with the
fictional example candidate. Boards are faked at their JSON interface. No AI."""
import json
from datetime import date, datetime, timedelta

from give_me_jobs import runs
from give_me_jobs.board import model
from give_me_jobs.config import load_settings
from give_me_jobs.sources import discover

from helpers import FakeBoards, gmj_in_process, job_of, jobs_file, posted_words, watch_only

ACME = 0  # sample job


def _published_on(app, tmp_path, published: str | None) -> None:
    """A Run finds Acme AI, published on this day (or with no posting date)."""
    path = jobs_file(tmp_path, ACME)
    jobs = json.loads(path.read_text(encoding="utf-8"))
    jobs[0]["published_at"] = published
    path.write_text(json.dumps(jobs), encoding="utf-8")
    runs.daily(app, from_file=path)


def _ago(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


def test_the_board_says_a_posting_date_as_12_nov_2026_and_how_long_ago_apart():
    now = datetime(2026, 12, 3, 9, 0)

    assert model.day(date(2026, 11, 12)) == "12 Nov 2026"
    assert model.posted("2026-11-12", now) == {"date": "Posted 12 Nov 2026", "age": "3 weeks ago"}
    assert model.posted("2026-12-02T10:00:00", now) == {"date": "Posted 2 Dec 2026", "age": "yesterday"}
    assert model.posted(None, now) == {"date": "Posting date not given"}


def test_a_card_says_when_its_posting_was_published_and_how_long_ago(app, tmp_path, board):
    _published_on(app, tmp_path, _ago(3))

    assert board.card("Acme AI")[1]["posted"] == posted_words(3, "3 days ago")


def test_a_card_without_a_posting_date_says_so(app, tmp_path, board):
    _published_on(app, tmp_path, None)

    assert board.card("Acme AI")[1]["posted"] == {"date": "Posting date not given"}


def test_a_latest_search_row_says_it_in_the_same_words_as_its_card(app, tmp_path, board):
    _published_on(app, tmp_path, _ago(1))

    row = board.get("/api/search").json()["jobs"][0]

    assert row["age"] == board.card("Acme AI")[1]["posted"] == posted_words(1, "yesterday")


def test_a_job_added_by_hand_has_no_posting_date_and_is_never_too_old(workspace, tmp_path, board):
    posting = tmp_path / "posting.txt"
    posting.write_text("Senior Product Manager. Remote, Brazil. Own the roadmap of our AI platform.", encoding="utf-8")

    done = gmj_in_process("add", "https://careers.example.com/jobs/senior-pm", "--company", "Handmade Co",
                          "--title", "Senior Product Manager", "--jd-file", str(posting))

    assert done.exit_code == 0, done.output
    _, card = board.card("Handmade Co")
    assert card["posted"] == {"date": "Posting date not given"}
    assert "days old" not in card.get("reason", "")  # never filtered out as too old


def test_a_job_added_by_hand_takes_the_posting_date_given(workspace, tmp_path, board):
    posting = tmp_path / "posting.txt"
    posting.write_text("Senior Product Manager. Remote, Brazil. Own the roadmap of our AI platform.", encoding="utf-8")

    done = gmj_in_process("add", "https://careers.example.com/jobs/senior-pm", "--company", "Handmade Co",
                          "--title", "Senior Product Manager", "--jd-file", str(posting), "--posted", _ago(2))

    assert done.exit_code == 0, done.output
    assert board.card("Handmade Co")[1]["posted"] == posted_words(2, "2 days ago")


def test_a_posting_date_not_written_as_a_date_is_refused_and_nothing_is_added(workspace, board):
    done = gmj_in_process("add", "https://careers.example.com/jobs/senior-pm", "--company", "Handmade Co",
                          "--title", "Senior Product Manager", "--posted", "12/11/2026")

    assert done.exit_code != 0
    assert "YYYY-MM-DD" in done.output
    assert not any(card["company"] == "Handmade Co"
                   for column in board.board()["columns"] for card in column["cards"])


def test_a_greenhouse_posting_with_only_an_update_date_has_no_posting_date(workspace):
    watch_only(workspace, [{"name": "Green Co", "ats": "greenhouse", "token": "greenco"}])
    listed = {"jobs": [
        {"id": 1, "title": "Product Manager", "updated_at": "2026-11-30T10:00:00-05:00"},
        {"id": 2, "title": "Senior Product Manager", "first_published": "2026-11-12T09:00:00-05:00",
         "updated_at": "2026-11-30T10:00:00-05:00"}]}

    jobs, _ = discover(load_settings(workspace),
                       http=FakeBoards({"https://boards-api.greenhouse.io/v1/boards/greenco/jobs": listed}))

    assert {job.title: job.published_at for job in jobs} == {
        "Product Manager": None, "Senior Product Manager": "2026-11-12"}


def test_a_job_with_no_posting_date_is_never_filtered_out_as_too_old(app, tmp_path):
    _published_on(app, tmp_path, None)

    assert job_of(app, "Acme AI")["stage"] != "filtered_out"


def test_the_page_shows_when_the_job_was_posted_once_on_a_row(board):
    """board-design 08 and 04: the compact row says how long ago it was posted under its role; the expanded row says
    the date (card-glance 03's words) only when the row shows when it was sent instead, so the date shows once. The
    browser test checks it on a real row."""
    page = board.get("/").text

    start = page.index("function renderCard")
    compact = page[start:page.index("function moreOf", start)]
    expanded = page[page.index("function moreOf"):page.index("function reasonsOf")]
    age = page[page.index("function ageOf"):page.index("function renderCard")]
    assert "ageOf(card, where)" in compact and "card.posted.age" in age, "the compact row says when it was posted"
    assert "card.sent === age) act.append(posted(card.posted))" in expanded, "the date, once the row shows the sending"