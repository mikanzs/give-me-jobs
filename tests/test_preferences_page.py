"""The Preferences page and the board view, in a real browser (skipped if Playwright's Chromium isn't installed):
what the Candidate sees and does on the page, including when the browser can't store anything."""
from contextlib import contextmanager

import pytest
import yaml
from playwright.sync_api import expect


def _chromium_ok():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _chromium_ok(), reason="playwright chromium not installed")

NO_STORAGE = """
for (const name of ["localStorage", "sessionStorage"]) {
  Object.defineProperty(window, name, {configurable: true,
    get() { throw new DOMException("The operation is insecure.", "SecurityError"); }});
}
"""  # as a browser does with site data blocked


@contextmanager
def _browser(board, storage: bool = True):
    """A page of the board in a real browser, with the page's own errors collected in `page.errors`."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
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
    return page.locator(".column h3").evaluate_all("nodes => nodes.map(n => n.firstChild.textContent)")


def _tracked(app, sample_jobs) -> None:
    app.ingest(sample_jobs)
    app.evaluate()


def _board_view(page, hide: str | None = None, sort: str | None = None) -> None:
    """Change the board view on the Preferences page, then go back to the board."""
    page.get_by_role("button", name="Preferences").click()
    view = page.locator("#board-view")
    if hide:
        view.get_by_label(f"Show {hide}").uncheck()
    if sort:
        view.get_by_label("Sort cards by").select_option(label=sort)
    page.get_by_role("button", name="Board").click()


def test_the_board_works_when_the_browser_cant_store_anything(app, sample_jobs, board):
    _tracked(app, sample_jobs)

    with _browser(board, storage=False) as page:
        assert "Review" in _columns(page) and page.locator(".card").count() > 0
        _board_view(page, hide="Review")

        assert "Review" not in _columns(page) and "Qualified" in _columns(page)
        page.get_by_role("button", name="Preferences").click()
        expect(page.locator("#board-view").get_by_text("This browser can't remember the board view")).to_be_visible()
        assert page.errors == []


def test_the_board_view_is_remembered_in_the_browser(app, sample_jobs, board):
    _tracked(app, sample_jobs)

    with _browser(board) as page:
        _board_view(page, hide="Review", sort="Company, A to Z")
        page.reload()
        page.locator(".card").first.wait_for()

        assert "Review" not in _columns(page)
        for column in page.locator(".column").all():
            companies = column.locator(".company").all_inner_texts()
            assert companies == sorted(companies, key=str.casefold)
        assert page.errors == []


def _local(workspace) -> dict:
    path = workspace / "config" / "settings.local.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


def test_the_candidate_changes_preferences_on_the_page(app, sample_jobs, board, workspace):
    _tracked(app, sample_jobs)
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
