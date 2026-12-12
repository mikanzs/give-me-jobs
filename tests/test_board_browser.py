"""The board in a real browser (skipped if Playwright's Chromium isn't installed): one smoke test that opens the board,
sees its stage list, the next decision and compact rows with a score colored by its chance, their route and location
tags, filters the list by stage, expands and collapses a row (by click and by keyboard, across a live refresh), opens
its full detail from the corner button and from the next decision, drags it from Submitted onto In process in the stage
list, and sees it move. Board design adds the keyboard move, the one-line Finish setup and Run now (with its launcher
stubbed: no real Run starts)."""
import re
from datetime import date, timedelta

import pytest

from helpers import chromium_ok, day_words, job_of


pytestmark = [pytest.mark.browser,
              pytest.mark.skipif(not chromium_ok(), reason="playwright chromium not installed")]

COLUMNS = ["Qualified", "Review", "Ready", "Needs you", "Unconfirmed", "Submitted", "In process", "Offer", "Closed"]


def _stage(page, name: str, count: int | None = None):
    """A stage in the board's stage list (board-design 08), by its name and, when given, its count."""
    said = rf"{re.escape(name)} \d+" if count is None else f"{re.escape(name)} {count}"
    return page.locator("#stages").get_by_role("button", name=re.compile(f"^{said}$"))


def test_rows_expand_in_place_open_their_detail_filter_by_stage_and_drag_onto_another_stage(app, sample_jobs, board):
    from playwright.sync_api import expect, sync_playwright
    app.ingest([j for j in sample_jobs if j.company in ("Acme AI", "PayLatam")])
    app.evaluate()
    uid = job_of(app, "Acme AI")["uid"]
    sent = date.today() - timedelta(days=16)  # its follow-up came due two days ago
    app.tracker.record_application(uid, submission_status="Submitted", current_status="Applied",
                                   application_date=sent.isoformat(),
                                   follow_up_date=(sent + timedelta(days=14)).isoformat())
    app.tracker.update_job(uid, stage="applied")
    app.tracker.update_job(job_of(app, "PayLatam")["uid"], stage="manual")  # Needs you: apply with your own account
    due = sent + timedelta(days=14)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            for name in COLUMNS:
                expect(_stage(page, name)).to_be_visible()
            expect(_stage(page, "All open", 2)).to_have_attribute("aria-pressed", "true")
            submitted = page.get_by_role("region", name="Submitted", exact=True)
            needs_you = page.get_by_role("region", name="Needs you", exact=True)
            detail = page.locator("#detail")

            # The next decision: the Job that needs the Candidate, what it needs, and Open for its detail.
            sign = page.locator("#next")
            expect(sign.get_by_role("heading", name="Needs you: PayLatam")).to_be_visible()
            expect(sign).to_contain_text("Apply on the employer's site with your own account")
            sign.get_by_role("button", name="Open PayLatam").click()
            expect(detail).to_be_visible()
            expect(detail).to_contain_text("PayLatam")
            detail.get_by_role("button", name="Close").click()

            # Compact by default: company, role, scores, route, status, and only the urgent lines.
            card = submitted.locator(".card").filter(has_text="Acme AI")
            expect(card.get_by_text("Senior Product Manager, AI Platform")).to_be_visible()
            fit = card.locator(".fit .chance")  # card-glance 02: colored by its chance, word kept
            expect(fit).to_contain_text("Excellent")
            expect(fit).to_have_attribute("data-chance", "high")
            expect(card.locator(".location-tag")).to_have_text(["International", "Remote: LATAM"])  # card-glance 04
            expect(card.locator(".route .stop")).to_have_text(  # passed stops say so in words, not only in colour
                ["Found, passed", "Qualified, passed", "Ready, passed", "Sent", "Offer"])
            expect(card.locator('.route [aria-current="step"]')).to_have_text("Sent")
            expect(card.locator(".stamp")).to_have_text("Confirmed")  # a confirmation was observed
            expect(card.get_by_text(f"Follow-up due since {day_words(due)}")).to_be_visible()
            expect(card.get_by_label("Move to")).to_be_hidden()
            expect(needs_you.locator(".card").filter(has_text="PayLatam").get_by_text(
                "Apply on the employer's site with your own account")).to_be_visible()

            # A stage in the stage list filters the list; All open shows every open Job again.
            _stage(page, "Needs you").click()
            expect(_stage(page, "Needs you")).to_have_attribute("aria-pressed", "true")
            expect(submitted).to_have_count(0)
            expect(needs_you.locator(".card")).to_have_count(1)
            _stage(page, "All open").click()
            expect(card).to_be_visible()

            # A click expands it in place, showing what cards show today; a second click collapses it. The company
            # and role are the row's toggle: a real button, beside the corner button, never around it.
            toggle = card.get_by_role("button", name="Acme AI Senior Product Manager, AI Platform", exact=True)
            expect(card).not_to_have_attribute("role", "button")
            card.get_by_text("Senior Product Manager, AI Platform").click()
            expect(card.get_by_label("Move to")).to_be_visible()
            expect(toggle).to_have_attribute("aria-expanded", "true")
            expect(detail).not_to_be_visible()
            card.locator(".more").get_by_text(re.compile("^Posted ")).click()  # anywhere on the row
            expect(card.get_by_label("Move to")).to_be_hidden()
            expect(toggle).to_have_attribute("aria-expanded", "false")

            # The corner button opens the full detail, by click or by Enter, and never toggles the row.
            corner = card.get_by_role("button", name="Open the full detail", exact=True)
            corner.click()
            expect(detail).to_be_visible()
            expect(detail).to_contain_text("Fit score breakdown")
            expect(toggle).to_have_attribute("aria-expanded", "false")
            detail.get_by_role("button", name="Close").click()
            expect(detail).not_to_be_visible()
            corner.focus()
            page.keyboard.press("Enter")
            expect(detail).to_contain_text("Fit score breakdown")
            detail.get_by_role("button", name="Close").click()
            expect(toggle).to_have_attribute("aria-expanded", "false")

            # Enter expands it from the keyboard; it stays expanded, and focused, while the board refreshes live.
            toggle.focus()
            page.keyboard.press("Enter")
            expect(toggle).to_have_attribute("aria-expanded", "true")
            app.tracker.update_job(job_of(app, "PayLatam")["uid"], stage="closed")  # a change the page picks up
            expect(_stage(page, "Closed", 1)).to_be_visible(timeout=10_000)  # 3 s polls
            expect(needs_you).to_have_count(0)
            expect(sign.get_by_role("heading", name="Nothing needs you now")).to_be_visible()
            expect(card.get_by_label("Move to")).to_be_visible()
            expect(toggle).to_be_focused()
            page.keyboard.press(" ")
            expect(toggle).to_have_attribute("aria-expanded", "false")
            expect(card.get_by_label("Move to")).to_be_hidden()

            card.drag_to(_stage(page, "In process"))
            asked = page.get_by_role("dialog")
            expect(asked).to_contain_text("Say which Response it is")
            asked.get_by_role("button", name="Interview", exact=True).click()

            in_process = page.get_by_role("region", name="In process", exact=True)
            moved = in_process.locator(".card").filter(has_text="Acme AI")
            expect(moved).to_be_visible()
            expect(submitted).to_have_count(0)
            expect(moved.locator('.route [aria-current="step"]')).to_have_text("Reply")
            moved.get_by_text("Senior Product Manager, AI Platform").click()
            expect(moved.get_by_text("Response: Interview")).to_be_visible()
        finally:
            browser.close()

    assert board.card("Acme AI")[0] == "In process"


def test_a_card_moves_from_the_keyboard_without_dragging(app, sample_jobs, board):
    """board-design: "Move to" on the expanded card moves it as a drop does, and asks the same question."""
    from playwright.sync_api import expect, sync_playwright
    app.ingest([j for j in sample_jobs if j.company == "Acme AI"])
    app.evaluate()
    uid = job_of(app, "Acme AI")["uid"]
    app.tracker.record_application(uid, submission_status="Submitted", current_status="Applied",
                                   application_date=date.today().isoformat())
    app.tracker.update_job(uid, stage="applied")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            submitted = page.get_by_role("region", name="Submitted", exact=True)
            card = submitted.locator(".card").filter(has_text="Acme AI")
            card.get_by_role("button", name="Acme AI Senior Product Manager, AI Platform", exact=True).focus()
            page.keyboard.press("Enter")
            moving = card.get_by_label("Move to")
            expect(moving).to_be_visible()
            moving.select_option(label="In process")
            asked = page.get_by_role("dialog")
            expect(asked).to_contain_text("Say which Response it is")
            asked.get_by_role("button", name="Interview", exact=True).click()
            in_process = page.get_by_role("region", name="In process", exact=True)
            expect(in_process.locator(".card").filter(has_text="Acme AI")).to_be_visible()
        finally:
            browser.close()

    assert board.card("Acme AI")[0] == "In process"


def test_an_expanded_row_is_short_and_leaves_the_rest_of_its_reasons_to_the_detail(app, sample_jobs, board):
    """board-design 04: an expanded row puts "Move to" before the reasons, shows the two strongest strengths and the
    first lacking item, then "N more in the detail", which opens the detail at the same reasons, every one by name (06),
    and leaves the row as it was. The posting
    date shows once. A row with no Fit score explanation shows no reasons at all."""
    from playwright.sync_api import expect, sync_playwright
    app.ingest([j for j in sample_jobs if j.company in ("Acme AI", "PayLatam")])
    app.evaluate()
    _, acme = board.card("Acme AI")
    assert (len(acme["strengths"]), len(acme["lacking"])) == (3, 2)  # the sample: three strengths, two lacking
    uid = job_of(app, "PayLatam")["uid"]
    app.tracker.record_application(uid, submission_status="Submitted", current_status="Interview",
                                   application_date=date.today().isoformat())
    app.tracker.update_job(uid, stage="applied", fit_score=None, fit_breakdown=None, fit_explanation=None)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            detail = page.locator("#detail")
            card = page.get_by_role("region", name="Qualified", exact=True).locator(".card").filter(has_text="Acme AI")
            toggle = card.get_by_role("button", name="Acme AI Senior Product Manager, AI Platform", exact=True)
            toggle.click()
            more = card.locator(".more")
            expect(more.get_by_label("Move to")).to_be_visible()
            expect(more).to_have_text(re.compile(r"^\s*Move to.*Why 91.*", re.S))  # Move to first, then the reasons
            expect(more.locator(".strength")).to_have_text([acme["strengths"][0], acme["strengths"][1]])
            expect(more.locator(".lacking")).to_have_text([acme["lacking"][0]])
            expect(card.get_by_text(re.compile("Posted"))).to_have_count(1)
            expect(card.get_by_text("In this column for less than an hour")).to_be_visible()

            more.get_by_role("button", name="2 more in the detail", exact=True).click()
            expect(detail).to_be_visible()
            expect(detail).to_contain_text("Fit score breakdown")
            why = detail.get_by_role("region", name="Why 91", exact=True)  # 06: the N more, found there by name
            expect(why.locator(".strength")).to_have_text(acme["strengths"])
            expect(why.locator(".lacking")).to_have_text(acme["lacking"])
            expect(why).to_be_in_viewport()
            detail.get_by_role("button", name="Close").click()
            expect(toggle).to_have_attribute("aria-expanded", "true")

            sent = page.get_by_role("region", name="In process", exact=True).locator(".card")
            sent.get_by_text("Product Manager, Payments Platform").click()
            expect(sent.get_by_label("Move to")).to_be_visible()
            expect(sent.get_by_text("Response: Interview")).to_be_visible()
            expect(sent.get_by_role("heading", name=re.compile("^Why"))).to_have_count(0)
            expect(sent.get_by_text(re.compile("more in the detail"))).to_have_count(0)
            expect(sent.get_by_text(re.compile("Submitted today"))).to_have_count(1)
        finally:
            browser.close()


def test_finish_setup_is_one_line_whose_steps_open_and_close_and_stay_as_left(app, sample_jobs, board):
    """board-design 01: a new workspace's Finish setup says how many steps are left, the next one with its fix button,
    and the steps not checked yet apart; "Show steps" opens the full list and "Hide steps" closes it, by mouse and by
    keyboard, and the list stays as it was left across a live refresh and coming back from the Preferences."""
    from playwright.sync_api import expect, sync_playwright
    app.ingest([j for j in sample_jobs if j.company == "Acme AI"])
    app.evaluate()

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            setup = page.get_by_role("region", name="Finish setup")
            line = setup.locator(".setup-line")
            # Claude Code is missing (AI option to do) and no schedule is installed; the browser isn't checked yet
            expect(line).to_contain_text("2 steps left")
            expect(line).to_contain_text("Next: AI option")
            expect(line).to_contain_text("1 not checked yet")
            expect(line.get_by_role("button", name="AI in Preferences", exact=True)).to_be_visible()
            expect(line.get_by_role("button", name="Check again", exact=True)).to_be_visible()
            steps = setup.get_by_role("list")
            expect(steps).to_be_hidden()
            expect(setup.locator(".setup-item.todo")).to_have_count(2)  # the marks match the line
            expect(setup.locator(".setup-item.unchecked")).to_have_count(1)

            show = setup.get_by_role("button", name="Show steps", exact=True)
            expect(show).to_have_attribute("aria-expanded", "false")
            show.click()
            hide = setup.get_by_role("button", name="Hide steps", exact=True)
            expect(steps).to_be_visible()
            expect(hide).to_have_attribute("aria-expanded", "true")

            app.tracker.update_job(job_of(app, "Acme AI")["uid"], stage="closed")  # a change the page picks up
            expect(_stage(page, "Closed", 1)).to_be_visible(timeout=10_000)
            expect(steps).to_be_visible()
            page.locator("#views").get_by_role("button", name="Preferences").click()
            page.locator("#views").get_by_role("button", name="Board").click()
            expect(setup.get_by_role("button", name="Hide steps", exact=True)).to_be_visible()
            expect(steps).to_be_visible()

            hide.focus()
            page.keyboard.press("Enter")
            expect(steps).to_be_hidden()
            expect(show).to_have_attribute("aria-expanded", "false")
            show.focus()
            page.keyboard.press(" ")
            expect(steps).to_be_visible()
            expect(hide).to_be_focused()

            # On a phone the line stays one line and keeps Check again while steps are not checked yet; opening the
            # steps never shows a second one.
            page.set_viewport_size({"width": 390, "height": 844})
            hide.click()
            again = line.get_by_role("button", name="Check again", exact=True)
            expect(again).to_be_visible()
            shown = again.bounding_box()
            assert shown["x"] + shown["width"] <= 390, shown  # on the screen, not pushed off it
            assert abs(shown["y"] - line.get_by_role("button", name="Show steps").bounding_box()["y"]) < 4  # one line
            show.click()
            expect(setup.get_by_role("button", name="Check again", exact=True).filter(visible=True)).to_have_count(1)
        finally:
            browser.close()


def test_the_next_decision_names_the_job_needs_you_lists_first_in_the_chosen_order(app, sample_jobs, board):
    """Review fix: the yellow band and the Needs you list follow the same "Sort Jobs by" choice."""
    from playwright.sync_api import expect, sync_playwright
    app.ingest([j for j in sample_jobs if not j.company.startswith("Acme")])
    app.evaluate()
    for row in app.tracker.jobs(stage=["qualified", "review"]):
        app.tracker.update_job(row["uid"], stage="manual")  # all wait on the Candidate
    waiting = [card["company"] for card in board.columns()["Needs you"]]
    by_company = sorted(waiting, key=str.casefold)
    assert len(waiting) >= 3 and by_company[0] != waiting[0], waiting  # the orders differ, so the test can tell

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            sign = page.locator("#next")
            expect(sign.get_by_role("heading", name=f"Needs you: {waiting[0]}", exact=True)).to_be_visible()
            page.locator("#views").get_by_role("button", name="Preferences").click()
            page.locator("#board-view-sort").select_option("company")
            page.locator("#views").get_by_role("button", name="Board").click()
            needs_you = page.get_by_role("region", name="Needs you", exact=True)
            expect(needs_you.locator(".card").first).to_contain_text(by_company[0])
            expect(sign.get_by_role("heading", name=f"Needs you: {by_company[0]}", exact=True)).to_be_visible()
            sign.get_by_role("button", name=f"Open {by_company[0]}").click()
            expect(page.locator("#detail")).to_contain_text(by_company[0])
        finally:
            browser.close()


def test_on_a_phone_the_stage_chips_show_needs_you_without_scrolling(app, sample_jobs, board):
    """Finish review: 390 wide, the stage chip row leaves out the group names (screen readers still hear each group by
    its name) and Needs you leads its group, as it leads the list, so it shows without scrolling the row; the stage
    list beside the rows keeps the stages in their order."""
    from playwright.sync_api import expect, sync_playwright
    app.ingest(sample_jobs)
    app.evaluate()
    app.tracker.update_job(app.tracker.jobs(stage=["qualified", "review"])[0]["uid"], stage="manual")
    assert board.columns()["Needs you"] and board.columns()["Qualified"]

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.goto(board.server.url)
            chip = _stage(page, "Needs you", 1)
            expect(chip).to_be_visible()
            shown = chip.bounding_box()
            assert shown["x"] >= 0 and shown["x"] + shown["width"] <= 390, shown  # in view, the row not scrolled
            before = page.locator("#stages").get_by_role("group", name="Before submitting", exact=True)
            expect(before).to_be_attached()
            assert before.get_by_role("heading").bounding_box()["width"] <= 1  # said, not shown
            expect(before.get_by_role("button")).to_have_text([re.compile(f"^{name} ") for name in
                                                              ("Needs you", "Qualified", "Review", "Ready")])
            page.set_viewport_size({"width": 1280, "height": 800})
            expect(before.get_by_role("button")).to_have_text([re.compile(f"^{name} ") for name in
                                                              ("Qualified", "Review", "Ready", "Needs you")])
        finally:
            browser.close()


def test_run_now_asks_first_in_assisted_mode_then_shows_the_run_running_and_finished(app, workspace, board):
    """board-design 02: with the launcher stubbed (it records the Run starting, as `gmj run-daily` would; no real
    Run starts), Run now asks first in Assisted mode, reads "Running…" while the Run works, and the header says
    how it ended once it has, by live refresh."""
    from datetime import datetime

    from playwright.sync_api import expect, sync_playwright

    from give_me_jobs.db import Tracker
    (workspace / "config" / "settings.local.yaml").write_text("apply:\n  mode: assisted\n", encoding="utf-8")
    board.server.reload()
    started = []

    def launcher(settings, mode):  # on the board's thread: its own connection, as the Run's program has
        tracker = Tracker(settings.data_dir / "tracker.db")
        started.append(tracker.start_run(mode))
        tracker.close()

    board.server.launcher = launcher

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            header = page.get_by_role("banner")
            expect(header).to_contain_text("No Run yet")
            run_now = header.get_by_role("button", name="Run now", exact=True)
            run_now.click()

            asked = page.get_by_role("dialog", name="Start a Run in Assisted mode?")
            expect(asked).to_contain_text("opens the browser and asks you before each submit")
            asked.get_by_role("button", name="Start the Run", exact=True).click()
            expect(header.get_by_role("button", name="Running…", exact=True)).to_be_disabled()
            expect(header).to_contain_text("Running since", timeout=10_000)
            assert len(started) == 1

            app.tracker.end_run(started[0], "finished", {})
            run = app.tracker.latest_run()
            begun, ended = (datetime.fromisoformat(run[at]) for at in ("started_at", "ended_at"))
            expect(header).to_contain_text(f"Last Run today at {begun:%H:%M}, finished at {ended:%H:%M} · Assisted",
                                           timeout=10_000)
            expect(run_now).to_be_enabled()
        finally:
            browser.close()


def test_while_dragging_only_the_stages_a_row_can_go_to_take_it_and_move_to_lists_only_those(app, sample_jobs, board):
    """board-moves 02: the stages a dragged row can't go to are dimmed and take no drop; Move to lists only the stages
    the row can go to, and a row that can't move says why."""
    from playwright.sync_api import expect, sync_playwright
    app.ingest([j for j in sample_jobs if j.company in ("Acme AI", "PayLatam")])
    app.evaluate()
    uid = job_of(app, "Acme AI")["uid"]
    app.tracker.record_application(uid, submission_status="Submitted", current_status="Applied",
                                   application_date=date.today().isoformat())
    app.tracker.update_job(uid, stage="applied")
    app.tracker.update_job(job_of(app, "PayLatam")["uid"], stage="closed", notes="not interested")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            row = page.get_by_role("region", name="Submitted", exact=True).locator(".card").filter(has_text="Acme AI")
            expect(row).to_be_visible()

            drag = page.evaluate_handle("() => new DataTransfer()")
            row.dispatch_event("dragstart", {"dataTransfer": drag})
            for name in ("In process", "Offer", "Closed"):
                expect(_stage(page, name)).not_to_have_class(re.compile("cannot-take"))
            for name in ("Qualified", "Review", "Ready", "Needs you", "Unconfirmed"):
                expect(_stage(page, name)).to_have_class(re.compile("cannot-take"))
            _stage(page, "Qualified").dispatch_event("dragover", {"dataTransfer": drag})
            _stage(page, "Qualified").dispatch_event("drop", {"dataTransfer": drag})
            row.dispatch_event("dragend", {"dataTransfer": drag})
            expect(_stage(page, "Qualified")).not_to_have_class(re.compile("cannot-take"))
            expect(page.locator("#notices .notice")).to_have_count(0)  # nothing was sent, so nothing was refused

            row.get_by_role("button", name=re.compile("^Acme AI")).first.click()
            options = row.get_by_label("Move to").locator("option")
            expect(options).to_have_text(["Choose a stage", "In process", "Offer", "Closed"])

            _stage(page, "Closed").click()
            closed = page.locator(".card").filter(has_text="PayLatam")
            closed.get_by_role("button", name=re.compile("^PayLatam")).first.click()
            expect(closed.locator(".move-to")).to_contain_text("closed without an Application")
            expect(closed.get_by_label("Move to")).to_have_count(0)
        finally:
            browser.close()

    assert board.card("Acme AI")[0] == "Submitted"


def test_the_result_of_a_move_shows_in_a_notice_in_view_wherever_the_list_is_scrolled(app, sample_jobs, board):
    """board-moves 03: a refusal stays in a corner notice, in view after a drop at the bottom of a long list, until Esc
    or its close button; a move that went through says so, and the notice fades on its own."""
    from playwright.sync_api import expect, sync_playwright
    app.ingest(sample_jobs)
    app.evaluate()
    for row in app.tracker.jobs():
        app.tracker.record_application(row["uid"], submission_status="Submitted", current_status="Applied",
                                       application_date=date.today().isoformat())
        app.tracker.update_job(row["uid"], stage="applied")
    refused = "The employer's site said no. Reload the board and try again."

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for size in ({"width": 1366, "height": 560}, {"width": 390, "height": 700}):
                page = browser.new_page(viewport=size)
                page.goto(board.server.url)
                last = page.get_by_role("region", name="Submitted", exact=True).locator(".card").last
                last.scroll_into_view_if_needed()
                company = last.locator(".company").inner_text()
                last = page.locator(".card").filter(has_text=company)
                page.route("**/api/move", lambda route: route.fulfill(
                    status=409, content_type="application/json", body='{"error": "%s"}' % refused))
                last.locator(".card-toggle").first.click()
                last.get_by_label("Move to").select_option(label="Offer")

                notice = page.locator("#notices .notice")
                expect(notice).to_have_count(1)
                expect(notice).to_contain_text(f"Not moved: {refused}")
                expect(notice).to_be_in_viewport()
                expect(notice).to_have_attribute("role", "alert")
                page.wait_for_timeout(7000)  # a refusal doesn't fade
                expect(notice).to_have_count(1)
                page.keyboard.press("Escape")
                expect(notice).to_have_count(0)

                last.get_by_label("Move to").select_option(label="Offer")
                expect(notice).to_have_count(1)
                notice.get_by_role("button", name="Close").click()
                expect(notice).to_have_count(0)

                page.unroute("**/api/move")
                page.mouse.move(5, 5)  # away from the corner: a notice under the pointer stays
                last.get_by_label("Move to").select_option(label="Offer")
                done = page.locator("#notices .notice")
                expect(done).to_contain_text(f"Moved {company} to Offer")
                expect(done).to_be_in_viewport()
                expect(done).to_have_count(0, timeout=10000)  # a move that went through fades on its own
                page.close()
        finally:
            browser.close()


def test_undo_on_the_notice_puts_a_job_back_where_it_was(app, sample_jobs, board):
    """board-moves 04: a move before submitting can be undone from its notice; the Undo itself can't."""
    from playwright.sync_api import expect, sync_playwright
    app.ingest([j for j in sample_jobs if j.company == "Acme AI"])
    app.evaluate()

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            row = page.locator(".card").filter(has_text="Acme AI")
            row.locator(".card-toggle").first.click()
            options = row.get_by_label("Move to").locator("option")
            expect(options).to_have_text(["Choose a stage", "Review", "Needs you: I'll apply on the employer's site", "Closed"])
            row.get_by_label("Move to").select_option(label="Review")

            notice = page.locator("#notices .notice")
            expect(notice).to_contain_text("Moved Acme AI to Review")
            expect(page.get_by_role("region", name="Review", exact=True)).to_contain_text("Acme AI")
            notice.get_by_role("button", name="Undo").click()

            expect(page.get_by_role("region", name="Qualified", exact=True)).to_contain_text("Acme AI")
            expect(notice).to_contain_text("Put Acme AI back in Qualified")
            expect(notice.get_by_role("button", name="Undo")).to_have_count(0)
        finally:
            browser.close()

    assert board.card("Acme AI")[0] == "Qualified"


def test_not_interested_asks_first_then_closes_the_job_and_undo_brings_it_back(app, sample_jobs, board):
    """board-moves 05: the open row and the detail have a "Not interested" button; it asks before closing the Job,
    Esc or Keep it changes nothing, and the notice's Undo puts the Job back."""
    from playwright.sync_api import expect, sync_playwright
    app.ingest([j for j in sample_jobs if j.company in ("Acme AI", "PayLatam")])
    app.evaluate()
    uid = job_of(app, "PayLatam")["uid"]
    app.tracker.record_application(uid, submission_status="Submitted", current_status="Applied",
                                   application_date=date.today().isoformat())
    app.tracker.update_job(uid, stage="applied")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            sent = page.locator(".card").filter(has_text="PayLatam")
            sent.locator(".card-toggle").first.click()
            expect(sent.get_by_role("button", name="Not interested")).to_have_count(0)  # sent: record Withdrawn

            row = page.locator(".card").filter(has_text="Acme AI")
            row.locator(".card-toggle").first.click()
            row.get_by_role("button", name="Not interested").click()
            asked = page.get_by_role("dialog")
            expect(asked).to_contain_text("Close Acme AI – Senior Product Manager, AI Platform?")
            expect(asked).to_contain_text("It won't be applied to. You can undo this from Closed.")
            page.keyboard.press("Escape")
            expect(asked).to_be_hidden()
            expect(page.get_by_role("region", name="Qualified", exact=True)).to_contain_text("Acme AI")

            row.get_by_role("button", name="Not interested").click()
            page.get_by_role("dialog").get_by_role("button", name="Keep it").click()
            expect(page.get_by_role("region", name="Qualified", exact=True)).to_contain_text("Acme AI")

            row.get_by_role("button", name="Not interested").click()
            page.get_by_role("dialog").get_by_role("button", name="Close it").click()
            notice = page.locator("#notices .notice")
            expect(notice).to_contain_text("Moved Acme AI to Closed")
            expect(page.get_by_role("region", name="Qualified", exact=True)).to_have_count(0)
            notice.get_by_role("button", name="Undo").click()
            expect(page.get_by_role("region", name="Qualified", exact=True)).to_contain_text("Acme AI")

            page.locator(".card").filter(has_text="Acme AI").get_by_role("button", name="Open the full detail").click()
            detail = page.locator("#detail")
            detail.get_by_role("button", name="Not interested").click()
            page.locator("#not-interested-ask").get_by_role("button", name="Close it").click()
            expect(detail).to_be_hidden()
            expect(page.locator("#notices .notice").last).to_contain_text("Moved Acme AI to Closed")
        finally:
            browser.close()

    assert board.card("Acme AI")[0] == "Closed"


def test_i_will_apply_myself_makes_a_blocked_job_yours_and_undo_puts_it_back(app, sample_jobs, board):
    """board-moves 07: a Job already waiting in Needs you (here Blocked) has an "I'll apply myself" button on the open
    row and in the detail; the notice says it is yours now and its Undo puts the Job back. A drag back can't."""
    from playwright.sync_api import expect, sync_playwright
    app.ingest([j for j in sample_jobs if j.company == "Acme AI"])
    app.evaluate()
    uid = job_of(app, "Acme AI")["uid"]
    app.tracker.update_job(uid, stage="blocked", notes="site requires an account login")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(board.server.url)
            row = page.locator(".card").filter(has_text="Acme AI")
            row.locator(".card-toggle").first.click()
            row.get_by_role("button", name="I'll apply myself").click()

            notice = page.locator("#notices .notice")
            expect(notice).to_contain_text("Acme AI is yours to apply to on the employer's site")
            expect(row.get_by_role("button", name="I'll apply myself")).to_have_count(0)
            notice.get_by_role("button", name="Undo").click()
            expect(notice).to_contain_text("Put Acme AI back in Needs you")

            page.locator(".card").filter(has_text="Acme AI").get_by_role("button", name="Open the full detail").click()
            page.locator("#detail").get_by_role("button", name="I'll apply myself").click()
            expect(page.locator("#detail")).to_be_hidden()
            expect(page.locator("#notices .notice").last).to_contain_text("is yours to apply to")
        finally:
            browser.close()

    assert app.tracker.job(uid)["stage"] == "manual"
