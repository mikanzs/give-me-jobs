"""Live refresh: while the board is open, its page asks every few seconds whether anything it shows may have changed
(the board's version), fetches the board again only then, and highlights the cards that moved; the header follows a
Run as it goes. Seam 2: the board's JSON interface, in-process, against a throwaway workspace with the fictional
example candidate."""
from datetime import datetime

from give_me_jobs import runs
from helpers import job_of, jobs_file, serving

NOON = datetime(2026, 11, 25, 12, 0, 10)
ACME, GRINGO = 0, 3  # sample jobs: qualified, filtered out (US only)


def _tracked(app, sample_jobs, company: str = "Acme AI") -> str:
    """This company's sample Job found and evaluated; its uid."""
    app.ingest([j for j in sample_jobs if j.company == company])
    app.evaluate()
    return job_of(app, company)["uid"]


def _at(board, when: datetime) -> None:
    """The board reads the time as `when`, and it stands still there."""
    board.server.clock = lambda: when


def _version(board) -> str:
    """The board's version, as the page polls it."""
    response = board.get("/api/board/version")
    assert response.status_code == 200, response.text
    return response.json()["version"]


def test_the_version_stays_the_same_while_nothing_on_the_board_changes(app, sample_jobs, board):
    _tracked(app, sample_jobs)
    _at(board, NOON)

    first = _version(board)
    board.board()  # the page fetching the board changes nothing

    assert _version(board) == first


def test_a_job_moving_to_another_column_changes_the_version_and_keeps_its_card(app, sample_jobs, board):
    uid = _tracked(app, sample_jobs)
    _at(board, NOON)
    before = _version(board)
    column, card = board.card("Acme AI")

    app.tracker.update_job(uid, stage="review")  # e.g. a Run, or the CLI, moved it

    assert _version(board) != before
    moved_to, moved = board.card("Acme AI")
    assert (column, moved_to) == ("Qualified", "Review")
    assert moved["key"] == card["key"]  # the same card: the page can tell it moved


def test_the_version_moves_on_every_minute_so_the_times_on_cards_stay_current(board):
    _at(board, datetime(2026, 11, 25, 12, 0, 10))
    first = _version(board)

    _at(board, datetime(2026, 11, 25, 12, 0, 50))
    assert _version(board) == first
    _at(board, datetime(2026, 11, 25, 12, 1, 5))  # "In this column for less than an hour" may now read "1 hour"
    assert _version(board) != first


def test_the_version_is_refused_to_other_hosts_and_other_sites_like_the_rest_of_the_board(board):
    port = board.server.port

    assert board.get("/api/board/version", headers={"Host": f"evil.example:{port}"}).status_code == 403
    assert board.get("/api/board/version", headers={"Origin": "https://evil.example"}).status_code == 403


def test_a_board_started_again_never_repeats_the_version_of_an_earlier_launch(workspace):
    versions = []
    for _ in range(2):  # a page left open while the board was closed and opened again must fetch it again
        with serving(workspace) as board:
            _at(board, NOON)
            versions.append(_version(board))

    assert versions[0] != versions[1]


def test_a_poll_during_a_run_shows_it_in_progress_and_the_jobs_found_so_far_then_when_it_finished(
        app, board, tmp_path, monkeypatch):
    during = {}
    evaluate = app.evaluate

    def looking_mid_run(*args, **kwargs):  # the Run has found its Jobs and is about to score them
        if not during:
            board_now = board.board()
            during.update(version=_version(board), header=board_now["header"],
                          hidden=[c["company"] for c in board_now["hidden"]["cards"]])
        return evaluate(*args, **kwargs)

    monkeypatch.setattr(app, "evaluate", looking_mid_run)
    before = _version(board)

    runs.daily(app, from_file=jobs_file(tmp_path, ACME, GRINGO), mode="assisted")

    assert during["version"] != before
    assert during["header"]["run"]["status"] == "In progress" and "ended" not in during["header"]["run"]
    assert sorted(during["hidden"]) == ["Acme AI", "Gringo Corp"]  # found, not scored yet
    after = _version(board)
    assert after != during["version"]
    run = app.tracker.latest_run()
    started, ended = (datetime.fromisoformat(run[at]) for at in ("started_at", "ended_at"))
    assert board.board()["header"]["run"] == {"when": f"today at {started:%H:%M}", "mode": "Assisted",
                                              "status": "Finished", "ended": f"today at {ended:%H:%M}"}
    assert board.card("Acme AI")[0] != "hidden"


def test_the_open_page_polls_the_boards_version_and_says_when_a_run_is_in_progress(board):
    page = board.get("/").text

    assert "/api/board/version" in page and "Run in progress" in page
