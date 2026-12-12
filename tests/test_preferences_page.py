"""The Preferences page and the board view, in a real browser (skipped if Playwright's Chromium isn't installed):
what the Candidate sees and does on the page, including when the browser can't store anything."""
from contextlib import contextmanager

import pytest
import yaml
from playwright.sync_api import expect

from helpers import chromium_ok


pytestmark = [pytest.mark.browser,
              pytest.mark.skipif(not chromium_ok(), reason="playwright chromium not installed")]

NO_STORAGE = """
for (const name of ["localStorage", "sessionStorage"]) {
  Object.defineProperty(window, name, {configurable: true,
    get() { throw new DOMException("The operation is insecure.", "SecurityError"); }});
}
"""  # as a browser does with site data blocked


@contextmanager
def _browser(board, storage: bool = True, width: int | None = None):
    """A page of the board in a real browser, with the page's own errors collected in `page.errors`; `width` makes the
    window that wide (390: a phone)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": width, "height": 844} if width else None)
            page.errors = []
            page.on("pageerror", lambda error: page.errors.append(str(error)))
            if not storage:
                page.add_init_script(NO_STORAGE)
            page.goto(board.server.url)
            page.locator(".card").first.wait_for()
            yield page
        finally:
            browser.close()


def _columns(page) -> list[str]:
    """The stages the board's stage list offers (board-design 08)."""
    return page.locator("#stages .stage-name").all_inner_texts()


def _all_tracked(app, sample_jobs) -> None:
    app.ingest(sample_jobs)
    app.evaluate()


def _board_view(page, hide: str | None = None, sort: str | None = None) -> None:
    """Change the board view on the Preferences page, then go back to the board."""
    page.get_by_role("button", name="Preferences").click()
    view = page.locator("#board-view")
    if hide:
        view.get_by_label(f"Show {hide}").uncheck()
    if sort:
        view.get_by_label("Sort Jobs by").select_option(label=sort)
    page.get_by_role("button", name="Board").click()


def test_the_board_works_when_the_browser_cant_store_anything(app, sample_jobs, board):
    _all_tracked(app, sample_jobs)

    with _browser(board, storage=False) as page:
        assert "Review" in _columns(page) and page.locator(".card").count() > 0
        _board_view(page, hide="Review")

        assert "Review" not in _columns(page) and "Qualified" in _columns(page)
        page.get_by_role("button", name="Preferences").click()
        expect(page.locator("#board-view").get_by_text("This browser can't remember the board view")).to_be_visible()
        assert page.errors == []


def test_the_board_view_is_remembered_in_the_browser(app, sample_jobs, board):
    _all_tracked(app, sample_jobs)

    with _browser(board) as page:
        _board_view(page, hide="Review", sort="Company, A to Z")
        page.reload()
        page.locator(".card").first.wait_for()

        assert "Review" not in _columns(page)
        for group in page.locator("#groups .group").all():
            companies = group.locator(".company").all_inner_texts()
            assert companies == sorted(companies, key=str.casefold)
        assert page.errors == []


def _local(workspace) -> dict:
    path = workspace / "config" / "settings.local.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


def test_the_candidate_changes_preferences_on_the_page(app, sample_jobs, board, workspace):
    _all_tracked(app, sample_jobs)
    shared = (workspace / "config" / "settings.yaml").read_bytes()

    with _browser(board) as page:
        page.get_by_role("button", name="Preferences").click()
        search = page.locator("#preferences-search")
        freshness = search.get_by_label("Freshness: oldest posting to consider (days)")
        freshness.fill("0")
        search.get_by_role("button", name="Save Search").click()
        expect(search.get_by_text("enter a whole number from 1 to 365").first).to_be_visible()
        assert _local(workspace) == {}

        freshness.fill("30")
        search.get_by_role("button", name="Save Search").click()
        search.get_by_text("Saved.").wait_for()
        assert _local(workspace) == {"search": {"max_age_days": 30}}  # only what changed

        applying = page.locator("#preferences-applying")
        applying.get_by_label("Apply mode").select_option("auto")
        applying.get_by_role("button", name="Save Applying").click()
        applying.get_by_text("Confirm that you want this.").wait_for()
        assert "apply" not in _local(workspace)
        applying.get_by_role("button", name="Yes, switch to auto mode").click()
        applying.get_by_text("Saved.").wait_for()
        assert _local(workspace)["apply"] == {"mode": "auto"}

        secrets = page.locator("#secrets")
        expect(secrets.get_by_text("Anthropic API key")).to_be_visible()
        expect(secrets.get_by_text("missing").first).to_be_visible()
        assert page.errors == []
    assert (workspace / "config" / "settings.yaml").read_bytes() == shared


def _sideways(page) -> int:
    """How far the page scrolls sideways (0: not at all)."""
    return page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")


def test_the_companies_to_watch_stack_one_block_per_company_on_a_phone(app, sample_jobs, board, workspace):
    _all_tracked(app, sample_jobs)
    (workspace / "config" / "companies.yaml").write_text(yaml.safe_dump({"companies": [
        {"name": "Acme AI", "ats": "greenhouse", "token": "acme-ai"},
        {"name": "PayLatam", "ats": "lever", "token": "paylatam"}]}), encoding="utf-8")

    with _browser(board, width=390) as page:
        page.get_by_role("button", name="Preferences").click()
        watch = page.locator("#preferences-search fieldset", has=page.get_by_text("Companies to watch"))
        first = watch.locator("tbody tr").first
        first.scroll_into_view_if_needed()

        for label in ("Company", "Hiring system", "Board name"):  # each field says what it is, on the field
            expect(first.get_by_text(label, exact=True)).to_be_visible()
        expect(first.get_by_label("Company")).to_have_value("Acme AI")
        expect(first.get_by_label("Hiring system")).to_have_value("greenhouse")
        expect(first.get_by_label("Board name")).to_have_value("acme-ai")
        name, ats = first.get_by_label("Company").bounding_box(), first.get_by_label("Hiring system").bounding_box()
        assert ats["y"] >= name["y"] + name["height"]  # stacked, not squeezed into one line
        assert _sideways(page) == 0

        remove = first.get_by_role("button", name="Remove")
        box = remove.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= 390
        remove.click()
        expect(watch.locator("tbody tr")).to_have_count(1)
        expect(watch.locator("tbody tr").first.get_by_label("Company")).to_have_value("PayLatam")
        assert page.errors == []


def test_the_companies_to_watch_are_a_table_with_column_heads_on_a_wide_screen(app, sample_jobs, board, workspace):
    _all_tracked(app, sample_jobs)

    with _browser(board, width=1366) as page:
        page.get_by_role("button", name="Preferences").click()
        watch = page.locator("#preferences-search fieldset", has=page.get_by_text("Companies to watch"))
        first = watch.locator("tbody tr").first
        expect(watch.locator("thead")).to_be_visible()
        name, ats = first.get_by_label("Company").bounding_box(), first.get_by_label("Hiring system").bounding_box()
        assert abs(ats["y"] - name["y"]) < 4  # one line per company
        assert first.bounding_box()["height"] < name["height"] + 16  # the column heads name the fields, once


def test_the_section_index_works_on_a_phone(app, sample_jobs, board):
    _all_tracked(app, sample_jobs)

    with _browser(board, width=390) as page:
        page.get_by_role("button", name="Preferences").click()
        index = page.get_by_role("navigation", name="Preferences sections")
        answers = index.get_by_role("link", name="Application answers")
        answers.scroll_into_view_if_needed()
        answers.click()
        heading = page.locator("#preferences-answers h3")
        expect(answers).to_have_attribute("aria-current", "location")
        below, top = index.bounding_box(), heading.bounding_box()
        assert top["y"] >= below["y"] + below["height"]  # not hidden under the index, which stays in reach
        assert top["y"] < 844 / 2

        page.locator("#preferences-search .actions button").scroll_into_view_if_needed()
        search = index.get_by_role("link", name="Search", exact=True)
        expect(search).to_have_attribute("aria-current", "location")
        def in_view() -> bool:  # the section being read is in view in the index
            row, chip = index.bounding_box(), search.bounding_box()
            return chip["x"] >= row["x"] and chip["x"] + chip["width"] <= row["x"] + row["width"]
        for _ in range(20):  # the row may scroll smoothly
            if in_view():
                break
            page.wait_for_timeout(100)
        assert in_view()
        assert _sideways(page) == 0
        assert page.errors == []


def test_a_save_says_how_it_went_beside_the_sections_save_button_and_keeps_the_focus_there(app, sample_jobs, board):
    _all_tracked(app, sample_jobs)

    with _browser(board, width=390) as page:
        page.get_by_role("button", name="Preferences").click()
        search = page.locator("#preferences-search")
        search.get_by_label("Freshness: oldest posting to consider (days)").fill("30")
        save = search.get_by_role("button", name="Save Search")
        save.focus()
        page.keyboard.press("Enter")

        said = search.get_by_role("status")
        expect(said).to_have_text("Saved.")
        expect(said).to_be_in_viewport()
        expect(search.get_by_role("button", name="Save Search")).to_be_focused()  # the keyboard carries on from here
        button, status = search.get_by_role("button", name="Save Search").bounding_box(), said.bounding_box()
        assert status["y"] - (button["y"] + button["height"]) < 24
        assert page.errors == []
