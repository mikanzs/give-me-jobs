"""The board in a real browser (skipped if Playwright's Chromium isn't installed): one smoke test that opens the board,
sees its columns and a card, drags the card from Submitted to In process, and sees it move."""
from datetime import date, timedelta

import pytest

from helpers import job_of


def _chromium_ok():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _chromium_ok(), reason="playwright chromium not installed")

COLUMNS = ["Qualified", "Review", "Ready", "Needs you", "Unconfirmed", "Submitted", "In process", "Offer", "Closed"]


def test_a_card_dragged_from_submitted_to_in_process_moves_there(app, sample_jobs, board):
    from playwright.sync_api import expect, sync_playwright
    app.ingest([j for j in sample_jobs if j.company == "Acme AI"])
    app.evaluate()
    uid = job_of(app, "Acme AI")["uid"]
    sent = date.today() - timedelta(days=3)
    app.tracker.record_application(uid, submission_status="Submitted", current_status="Applied",
                                   application_date=sent.isoformat(),
                                   follow_up_date=(sent + timedelta(days=14)).isoformat())
    app.tracker.update_job(uid, stage="applied")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            for name in COLUMNS:
                expect(page.get_by_role("region", name=name, exact=True)).to_be_visible()
            submitted = page.get_by_role("region", name="Submitted", exact=True)
            in_process = page.get_by_role("region", name="In process", exact=True)
            card = submitted.get_by_role("article").filter(has_text="Acme AI")
            expect(card).to_contain_text("Submitted 3 days ago")

            card.drag_to(in_process)
            asked = page.get_by_role("dialog")
            expect(asked).to_contain_text("Say which Response it is")
            asked.get_by_role("button", name="Interview", exact=True).click()

            moved = in_process.get_by_role("article").filter(has_text="Acme AI")
            expect(moved).to_contain_text("Response: Interview")
            expect(submitted.get_by_role("article")).to_have_count(0)
        finally:
            browser.close()

    assert board.card("Acme AI")[0] == "In process"
