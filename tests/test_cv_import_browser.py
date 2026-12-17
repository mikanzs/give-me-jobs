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
    (workspace / "profile" / "master_profile.yaml").unlink()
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
