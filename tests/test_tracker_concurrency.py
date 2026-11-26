"""A scheduled Run and the board write to the same tracker at the same time (seam 1: two agents on one throwaway
workspace, so two connections to one tracker). Neither fails on a lock."""
import threading
import time

from helpers import job_of, reloaded


def test_the_board_can_write_while_a_run_carries_on_after_a_timeline_event(workspace, sample_jobs):
    run, board = reloaded(workspace), reloaded(workspace)
    run.ingest(sample_jobs)
    uid = job_of(run, "PayLatam")["uid"]

    run.tracker.event(uid, "evaluated", "qualified score=80")  # then the Run carries on: the AI, the browser...
    board.actions.dismiss(uid)

    after = reloaded(workspace)
    assert after.tracker.job(uid)["stage"] == "closed"
    assert [(e["kind"], e["detail"]) for e in after.tracker.timeline(uid)][-2:] == [
        ("evaluated", "qualified score=80"), ("closed", "not interested")]


def test_a_run_can_write_while_the_board_is_reading(workspace, sample_jobs):
    run, board = reloaded(workspace), reloaded(workspace)
    run.ingest(sample_jobs)
    reading = board.tracker.conn.execute("SELECT uid, stage FROM jobs ORDER BY uid")  # one row at a time
    first = reading.fetchone()

    run.tracker.update_job(first["uid"], stage="closed")

    rest = reading.fetchall()
    assert len(rest) == len(run.tracker.jobs()) - 1  # the board read on undisturbed
    assert board.tracker.job(first["uid"])["stage"] == "closed"  # and sees the change on its next read


def test_two_writers_at_once_take_turns_instead_of_failing(workspace, sample_jobs):
    run = reloaded(workspace)
    run.ingest(sample_jobs)
    uid = job_of(run, "PayLatam")["uid"]
    outcome = {}

    def board_dismisses():
        try:
            reloaded(workspace).actions.dismiss(uid)
            outcome["done"] = time.monotonic()
        except Exception as e:  # what the Candidate would see on the board
            outcome["failed"] = f"{type(e).__name__}: {e}"

    run.tracker.conn.execute("BEGIN IMMEDIATE")  # the Run in the middle of writing
    board = threading.Thread(target=board_dismisses)
    board.start()
    time.sleep(0.5)
    run.tracker.update_job(uid, notes="materials ready")  # the Run's write, then its commit
    released = time.monotonic()
    board.join(timeout=30)

    assert "failed" not in outcome, outcome["failed"]
    assert outcome["done"] >= released  # the board waited for the Run, then wrote
    job = reloaded(workspace).tracker.job(uid)
    assert (job["stage"], job["notes"]) == ("closed", "not interested")


def test_a_run_is_recorded_while_the_board_is_writing(workspace):
    board = reloaded(workspace)
    outcome = {}

    def run_starts_and_ends():
        try:
            tracker = reloaded(workspace).tracker
            tracker.end_run(tracker.start_run("dry_run"), "finished", {"found": 0})
        except Exception as e:
            outcome["failed"] = f"{type(e).__name__}: {e}"

    board.tracker.conn.execute("BEGIN IMMEDIATE")  # the board in the middle of writing
    run = threading.Thread(target=run_starts_and_ends)
    run.start()
    time.sleep(0.5)
    board.tracker.commit()
    run.join(timeout=30)

    assert "failed" not in outcome, outcome["failed"]
    assert [(r["apply_mode"], r["status"]) for r in board.tracker.runs()] == [("dry_run", "finished")]
