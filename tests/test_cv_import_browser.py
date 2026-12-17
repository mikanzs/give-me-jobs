"""Your CV on the board, in a real browser (spec cv-import; skipped if Playwright's Chromium isn't installed). The AI
is faked: it reads the fictional example candidate's CV into her Fact bank."""
from pathlib import Path

import pytest
import yaml

from helpers import FakeAI, chromium_ok

pytestmark = [pytest.mark.browser,
              pytest.mark.skipif(not chromium_ok(), reason="playwright chromium not installed")]

EXAMPLE = Path(__file__).resolve().parents[1] / "profile.example"


def example_fact_bank() -> dict:
    return yaml.safe_load((EXAMPLE / "master_profile.yaml").read_text(encoding="utf-8"))


def test_finish_setup_leads_to_your_cv_where_a_cv_is_uploaded_read_and_shown_or_refused(workspace, board, tmp_path):
    from playwright.sync_api import expect, sync_playwright
    (workspace / "profile" / "master_profile.yaml").unlink()  # a new Candidate: no Fact bank and no CV yet
    (workspace / "profile" / "master_cv.pdf").unlink()
    board.server.ai = FakeAI(example_fact_bank())
    text_file = tmp_path / "cv.txt"
    text_file.write_text("Marina Costa Ventura", encoding="utf-8")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            setup = page.get_by_role("region", name="Finish setup")
            setup.locator(".setup-line").get_by_role("button", name="Your CV", exact=True).click()  # the next step
            cv = page.get_by_role("region", name="Your CV", exact=True)
            expect(cv).to_be_visible()
            expect(page.locator("#views").get_by_role("button", name="Your CV")).to_have_attribute("aria-pressed",
                                                                                                  "true")

            cv.locator('input[type="file"]').set_input_files(str(text_file))
            expect(cv.get_by_role("alert")).to_contain_text("PDF or Word (.docx)")

            cv.locator('input[type="file"]').set_input_files(str(EXAMPLE / "master_cv.pdf"))
            draft = cv.get_by_role("region", name="What was read")
            expect(draft).to_contain_text("Arara Pagamentos", timeout=10_000)
            expect(draft).to_contain_text("Senior Product Manager")
            expect(draft).to_contain_text("Launched instant payouts over Pix for 2,500 merchants")
            expect(cv.get_by_role("alert")).to_be_hidden()
        finally:
            browser.close()


def test_the_draft_is_used_or_discarded_from_its_review_and_the_cv_in_use_shows_its_readability(workspace, board):
    from playwright.sync_api import expect, sync_playwright

    from helpers import answering
    answering(workspace, "identity", current_title="Product Manager")
    board.server.ai = FakeAI(example_fact_bank())

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            page.locator("#views").get_by_role("button", name="Your CV").click()
            cv = page.get_by_role("region", name="Your CV", exact=True)
            draft = cv.get_by_role("region", name="What was read")
            in_use = cv.get_by_role("region", name="Your CV in use")
            expect(in_use).to_contain_text("master_cv.pdf")  # the example candidate's CV, copied to the workspace

            # a CV is in use: choosing another asks first, and Keep current or Esc uploads nothing (ticket 04)
            ask = page.get_by_role("dialog", name="Replace your CV?")
            for keep in ("button", "Escape"):
                cv.locator('input[type="file"]').set_input_files(str(EXAMPLE / "master_cv.pdf"))
                expect(ask).to_be_visible()
                expect(ask).to_contain_text("will be overwritten")
                expect(ask.get_by_role("button", name="Keep current")).to_be_focused()
                if keep == "button":
                    ask.get_by_role("button", name="Keep current").click()
                else:
                    page.keyboard.press("Escape")
                expect(ask).to_be_hidden()
                expect(draft).to_be_hidden()
                assert board.get("/api/cv").json()["cv"]["state"] == "none"

            cv.locator('input[type="file"]').set_input_files(str(EXAMPLE / "master_cv.pdf"))
            ask.get_by_role("button", name="Replace").click()
            expect(draft).to_contain_text("Current title: Product Manager → Senior Product Manager", timeout=10_000)
            draft.get_by_role("button", name="Use this").click()
            expect(draft).to_be_hidden()
            expect(cv.get_by_role("status")).to_contain_text("in use")
            expect(in_use).to_contain_text("risk of not being scored")
            expect(in_use.get_by_role("listitem").first).to_be_visible()

            cv.locator('input[type="file"]').set_input_files(str(EXAMPLE / "master_cv.pdf"))
            ask.get_by_role("button", name="Replace").click()
            expect(draft).to_be_visible(timeout=10_000)
            draft.get_by_role("button", name="Discard").click()
            expect(draft).to_be_hidden()
            expect(in_use).to_contain_text("master_cv.pdf")
        finally:
            browser.close()
