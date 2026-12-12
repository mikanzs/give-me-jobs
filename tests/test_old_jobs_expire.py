"""board-moves 06: Jobs not applied to are closed as Expired once their posting is older than the Candidate's limit
(Preferences, default 30 days). Seam 2: a Run in-process on the fictional example candidate, then what the board,
the daily report and the Preferences page say; an expired Job can be put back (seam 1)."""
from datetime import date, timedelta
from pathlib import Path

import yaml

from give_me_jobs import runs
from give_me_jobs.config import load_settings
from give_me_jobs.pipeline import App
from helpers import job_of, jobs_file


def _aged(app, company: str, days: int, **job) -> str:
    """The company's Job, its posting published `days` ago (and these other fields)."""
    uid = job_of(app, company)["uid"]
    app.tracker.update_job(uid, published_at=(date.today() - timedelta(days=days)).isoformat(), **job)
    return uid


def _found(app, sample_jobs) -> None:
    app.ingest(sample_jobs)
    app.evaluate()


def _run(app, tmp_path) -> dict:
    return runs.daily(app, from_file=jobs_file(tmp_path))


def test_a_run_closes_jobs_not_applied_to_whose_posting_is_older_than_the_limit(app, sample_jobs, board, tmp_path):
    _found(app, sample_jobs)
    acme = _aged(app, "Acme AI", 31)                                  # Qualified
    data = _aged(app, "DataGmbH", 45)                                 # Low fit
    trappy = _aged(app, "Trappy", 40, stage="manual", notes="site requires an account login")
    fresh = _aged(app, "PayLatam", 29)                                # under the limit
    sent = _aged(app, "BuildFast", 90, stage="applied")
    app.tracker.record_application(sent, submission_status="Submitted", current_status="Applied",
                                   application_date=date.today().isoformat())

    done = _run(app, tmp_path)

    assert sorted(done["expire"]) == sorted([acme, data, trappy])
    assert app.tracker.job(fresh)["stage"] != "closed"
    assert app.tracker.job(sent)["stage"] == "applied"  # an Application is never expired
    column, card = board.card("Acme AI")
    assert (column, card["reason"]) == ("Closed", "Expired")
    assert board.board()["header"]["run"]["said"].endswith("· 3 Jobs expired")
    report = Path(done["report"]).read_text(encoding="utf-8")
    assert "- Expired (not applied to, older than 30 days): **3**" in report


def test_the_limit_is_a_preference(workspace, app, sample_jobs, board, tmp_path):
    preferences = board.get("/api/preferences").json()
    search = {f["key"]: f for s in preferences["sections"] for f in s["fields"] if s["key"] == "search"}
    assert (search["expire_after_days"]["value"], search["expire_after_days"]["label"]) == (
        30, "Close Jobs not applied to after (days)")

    (workspace / "config" / "settings.local.yaml").write_text(
        yaml.safe_dump({"search": {"expire_after_days": 60}}), encoding="utf-8")
    app = App(load_settings(workspace))
    _found(app, sample_jobs)
    acme = _aged(app, "Acme AI", 45)

    _run(app, tmp_path)

    assert app.tracker.job(acme)["stage"] != "closed"


def test_a_job_with_no_posting_date_is_aged_from_when_it_was_found(app, sample_jobs, tmp_path):
    _found(app, sample_jobs)
    found_long_ago = (date.today() - timedelta(days=35)).isoformat()
    acme = job_of(app, "Acme AI")["uid"]
    app.tracker.update_job(acme, published_at=None, discovered_at=found_long_ago)

    _run(app, tmp_path)

    assert app.tracker.job(acme)["stage"] == "closed"


def test_an_expired_job_can_be_put_back_where_it_was(app, sample_jobs, board, tmp_path):
    _found(app, sample_jobs)
    _aged(app, "Acme AI", 31)
    _run(app, tmp_path)
    assert board.card("Acme AI")[1]["moves"] == ["qualified"]

    _, card = board.card("Acme AI")
    back = board.change("/api/move", {"card": card["key"], "to": "qualified"})

    assert (back.status_code, back.json()) == (200, {"column": "Qualified"})
    opened = board.get(f"/api/cards/{card['key']}").json()
    said = [e["what"] for e in opened["timeline"]]
    assert "Closed: expired, posted 31 days ago" in said and said[-1] == "You put it back in Qualified"


def test_manual_jobs_get_the_posting_check_too(workspace, sample_jobs, monkeypatch):
    from give_me_jobs.monitor import email_monitor, liveness
    (workspace / "config" / "settings.local.yaml").write_text(
        yaml.safe_dump({"monitor": {"liveness_check": True}}), encoding="utf-8")
    app = App(load_settings(workspace))
    _found(app, sample_jobs)
    trappy = _aged(app, "Trappy", 1, stage="manual", notes="site requires an account login")
    checked = []
    monkeypatch.setattr(email_monitor, "run", lambda *a, **k: {})
    monkeypatch.setattr(liveness, "check", lambda job, http=None: (checked.append(job["uid"]) or False, "HTTP 404"))

    app.monitor()

    assert trappy in checked
    assert app.tracker.job(trappy)["stage"] == "closed"


def test_a_job_you_put_back_after_it_expired_stays_open_at_the_next_run(app, sample_jobs, board, tmp_path):
    _found(app, sample_jobs)
    acme = _aged(app, "Acme AI", 31)
    _run(app, tmp_path)
    app.actions.put_back(acme)

    done = _run(app, tmp_path)

    assert acme not in done["expire"]
    assert app.tracker.job(acme)["stage"] != "closed"  # still yours to apply to (this Run even prepared it)
