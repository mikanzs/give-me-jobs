"""Latest search: every Job first found in a Run, ranked by Fit score, with the filtered-out ones apart and saying
why; earlier Runs to pick from; and each row opening the same detail as its card.
Seam 2: the board's JSON interface, in-process, against a throwaway workspace with the fictional example candidate."""
import json
import re
from datetime import date, datetime, timedelta

from give_me_jobs import db, runs

from helpers import day_words, jobs_file, posted_words, texts

ACME, PAYLATAM, GRINGO, SAASY, TIMEZONECO, TRAPPY, OLDCO = 0, 2, 3, 4, 8, 9, 10  # sample jobs


def _run(app, tmp_path, *picks: int) -> int:
    """A Run finding the picked sample jobs, each published 2 days ago but OldCo's, 40 days ago; its id."""
    path = jobs_file(tmp_path, *picks)
    jobs = json.loads(path.read_text(encoding="utf-8"))
    for job in jobs:
        if job["company"] == "OldCo":
            job["published_at"] = (date.today() - timedelta(days=40)).isoformat()
    path.write_text(json.dumps(jobs), encoding="utf-8")
    return runs.daily(app, from_file=path)["run"]


def _search(board, path: str = "/api/search") -> dict:
    response = board.get(path)
    assert response.status_code == 200, response.text
    return response.json()


def test_the_latest_search_lists_the_jobs_first_found_in_the_latest_run_ranked_by_fit_score(app, tmp_path, board):
    _run(app, tmp_path, ACME)
    _run(app, tmp_path, ACME, TIMEZONECO, PAYLATAM, TRAPPY)  # Acme AI: seen again

    search = _search(board)

    assert [(row["company"], row["fit"]["score"]) for row in search["jobs"]] == [
        ("Trappy", 91), ("PayLatam", 83), ("TimeZoneCo", 73)]
    trappy = search["jobs"][0]
    assert {k: v for k, v in trappy.items() if k != "key"} == {
        "company": "Trappy", "title": "Senior Product Manager", "source": "Lever",
        "fit": {"score": 91, "word": "Excellent", "chance": "high"},
        "ats": {"percent": 79, "label": "Rough estimate (no AI)"},
        "eligibility": "Hires where you live", "age": posted_words(2, "2 days ago"),
        "location_tags": ["International", "Remote: LATAM"],
        "route": [{"stop": "Found", "state": "passed"}, {"stop": "Review", "state": "current"},  # board-design 09
                  {"stop": "Ready", "state": "future"}, {"stop": "Sent", "state": "future"},
                  {"stop": "Offer", "state": "future"}]}
    assert search["jobs"][2]["eligibility"] == "Likely hires where you live"
    assert search["jobs"][2]["source"] == "We Work Remotely"


def test_filtered_out_jobs_are_apart_and_each_says_why(app, tmp_path, board):
    _run(app, tmp_path, GRINGO, ACME, SAASY, OLDCO)

    search = _search(board)

    assert [row["company"] for row in search["jobs"]] == ["Acme AI"]
    filtered = {row["company"]: row for row in search["filtered"]}
    assert list(filtered) == ["Gringo Corp", "SaaSy", "OldCo"]  # in the order found
    assert filtered["SaaSy"]["reason"] == "Not a role you're searching for (the title contains 'product marketing')"
    assert filtered["OldCo"]["reason"] == "The posting was 40 days old (your limit is 14 days)"
    assert filtered["OldCo"]["age"] == posted_words(40, "5 weeks ago")
    assert filtered["Gringo Corp"]["reason"] == "Doesn't hire where you live (Only hires in: US)"
    assert {k: v for k, v in filtered["Gringo Corp"].items() if k not in ("key", "reason")} == {
        "company": "Gringo Corp", "title": "Senior Product Manager", "source": "Ashby",
        "eligibility": "Doesn't hire where you live", "age": posted_words(2, "2 days ago"),
        "location_tags": []}  # never scored: no Fit, no ATS; open only to the US: no Remote: US


def _at(monkeypatch, days_ago: int, hour: int, minute: int) -> datetime:
    """What the agent records from now on happens at this time of the day, this many days ago; that moment."""
    when = (datetime.now() - timedelta(days=days_ago)).replace(hour=hour, minute=minute, second=0, microsecond=0)
    monkeypatch.setattr(db, "now_iso", lambda: when.isoformat())
    return when


def test_earlier_runs_can_be_picked_newest_first(app, tmp_path, board, monkeypatch):
    first = _at(monkeypatch, 2, 9, 30)
    _run(app, tmp_path, ACME, GRINGO)
    _at(monkeypatch, 1, 8, 5)
    runs.daily(app, from_file=jobs_file(tmp_path, PAYLATAM), mode="assisted")
    _at(monkeypatch, 0, 7, 0)
    _run(app, tmp_path, ACME, PAYLATAM)  # nothing new

    latest = _search(board)

    assert [{k: v for k, v in run.items() if k != "key"} for run in latest["runs"]] == [
        {"when": "today at 07:00", "mode": "Dry run", "status": "Finished", "found": "No new Jobs"},
        {"when": "yesterday at 08:05", "mode": "Assisted", "status": "Finished", "found": "1 new Job"},
        {"when": f"{day_words(first)} at 09:30", "mode": "Dry run", "status": "Finished",
         "found": "2 new Jobs"}]
    assert latest["run"] == latest["runs"][0]["key"] and latest["jobs"] == latest["filtered"] == []

    earliest = _search(board, f"/api/search/{latest['runs'][2]['key']}")

    assert earliest["run"] == latest["runs"][2]["key"]
    assert [row["company"] for row in earliest["jobs"]] == ["Acme AI"]
    assert [row["company"] for row in earliest["filtered"]] == ["Gringo Corp"]
    assert earliest["runs"] == latest["runs"]


def test_before_the_first_run_the_latest_search_is_empty(board):
    assert _search(board) == {"runs": [], "run": None, "jobs": [], "filtered": []}


def test_a_run_the_board_doesnt_know_says_so(app, tmp_path, board):
    _run(app, tmp_path, ACME)
    known = _search(board)["run"]

    for key in ("0123456789abcdef", known[::-1]):
        response = board.get(f"/api/search/{key}")
        assert response.status_code == 404
        assert response.json() == {"error": "That Run isn't on the board any more. Reload the board."}


def test_each_row_opens_the_same_detail_as_its_card(app, tmp_path, board):
    _run(app, tmp_path, ACME, GRINGO, TRAPPY)
    search = _search(board)

    for row in search["jobs"] + search["filtered"]:
        assert row["key"] == board.card(row["company"])[1]["key"]
        response = board.get(f"/api/cards/{row['key']}")
        assert response.status_code == 200, response.text
        assert (response.json()["company"], response.json()["title"]) == (row["company"], row["title"])


CODES = re.compile(  # internal codes, never plain words that happen to share them ("Likely hires where you live")
    r"(?i:[a-z]+_[a-z_]+|prepared|heuristic|Pending(?! question))"
    r"|(?:ELIGIBLE|LIKELY|UNCLEAR|INELIGIBLE|READY|LIGHT_OPTIMIZATION|CUSTOM_CV|MANUAL_REVIEW)")


def test_the_latest_search_carries_no_internal_ids_or_codes(app, tmp_path, board):
    _run(app, tmp_path)  # every sample job
    app.tracker.start_run("auto")  # a Run in progress, finding nothing yet

    searches = [_search(board, f"/api/search/{run['key']}") for run in _search(board)["runs"]]

    words = texts(searches, skip=("key", "run"))
    assert len(searches) == 2 and len(searches[1]["jobs"]) == 6 and len(searches[1]["filtered"]) == 5
    assert [t for t in words if CODES.search(t)] == []
    assert [r["uid"] for r in app.tracker.jobs() if any(r["uid"][:8] in t for t in words)] == []
    assert {run["status"] for run in searches[0]["runs"]} == {"In progress", "Finished"}


def test_while_a_run_is_in_progress_the_jobs_not_scored_yet_come_last_with_no_scores(app, sample_jobs, board):
    run = app.tracker.start_run("dry_run")
    found = [j for j in sample_jobs if j.company in ("Acme AI", "PayLatam", "Trappy")]
    app.ingest(found, run)
    app.evaluate([j.uid for j in found if j.company == "PayLatam"])

    search = _search(board)

    assert [(row["company"], "fit" in row, "ats" in row) for row in search["jobs"]] == [
        ("PayLatam", True, True), ("Acme AI", False, False), ("Trappy", False, False)]
    assert search["jobs"][1]["eligibility"] == "Not checked yet"
    assert search["runs"][0]["status"] == "In progress" and search["runs"][0]["found"] == "3 new Jobs"


def test_the_page_has_a_latest_search_tab_whose_rows_open_the_card_detail(board):
    page = board.get("/").text

    for words in ('data-view="latest"', "Latest search", "/api/search", "Filtered out", "Fit score", "ATS match",
                  "Eligibility", "Found on", "Posted", "Why", "Run", "openDetail(row.dataset.key)"):
        assert words in page, words


def test_each_row_shows_its_route_as_its_card_does_and_a_filtered_out_one_says_why_instead(app, tmp_path, board):
    _run(app, tmp_path, ACME, SAASY)  # board-design 09: rows in the departures-row form
    app.actions.dismiss(next(r["uid"] for r in app.tracker.jobs() if r["company"] == "Acme AI"))

    search = _search(board)

    assert search["jobs"][0]["route"] == [{"stop": "Found", "state": "passed"},
                                          {"stop": "Closed", "state": "current"}]
    assert board.card("Acme AI")[1]["route"] == search["jobs"][0]["route"]
    assert "route" not in search["filtered"][0] and search["filtered"][0]["reason"]
