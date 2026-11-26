"""Seam 2: the Finish setup checklist, through the board's JSON interface, against the throwaway workspace; and the
same workspace's `gmj doctor`, which computes it with the same checks.

No real browser install, scheduler, Claude Code or network: the schedule is the fake scheduler on PATH, Claude Code is
missing (or the fake), and "the browser isn't installed" is Playwright looking in an empty folder."""
import platform

import pytest
import yaml

from helpers import gmj_in_process
from test_claude_code import NOT_SIGNED_IN, FakeClaude


def _chromium_ok() -> bool:
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        return True
    except Exception:
        return False


needs_chromium = pytest.mark.skipif(not _chromium_ok(), reason="playwright chromium not installed")

REQUIRED = ["Fact bank", "Application answers", "AI option", "Browser automation", "Schedule"]


@pytest.fixture()
def no_browser(tmp_path, monkeypatch):
    """Playwright finds no browser installed: it looks for one in an empty folder."""
    empty = tmp_path / "no browsers here"
    empty.mkdir()
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(empty))


def every_answer_given(workspace) -> None:
    """The example candidate's Application answers with every unknown one answered."""
    path = workspace / "profile" / "application_answers.yaml"

    def given(node):
        return {k: given(v) for k, v in node.items()} if isinstance(node, dict) else "Yes" if node is None else node

    path.write_text(yaml.safe_dump(given(yaml.safe_load(path.read_text(encoding="utf-8"))), allow_unicode=True),
                    encoding="utf-8")


def schedule_installed(scheduler, workspace) -> None:
    """The schedule as `gmj schedule install` leaves it for this workspace, in the fake scheduler."""
    if platform.system() == "Windows":
        for kind in ("daily", "weekly"):
            scheduler.add_task(f"give-me-jobs-{kind}", run=f'"{workspace / "data" / f"run-{kind}.cmd"}"',
                               next_run="26/11/2026 09:00:00")
    else:
        scheduler.set_crontab("".join(f"0 9 * * 1 cd '{workspace}' && python -m give_me_jobs.cli run-{kind} >> log "
                                      "2>&1 # give-me-jobs\n" for kind in ("daily", "weekly")))


def preferences(workspace, **values) -> None:
    (workspace / "config" / "settings.local.yaml").write_text(yaml.safe_dump(values), encoding="utf-8")


def checklist(board) -> dict:
    response = board.get("/api/setup")
    assert response.status_code == 200, response.text
    return response.json()


def to_do(found: dict) -> list[str]:
    """The required items the checklist says are still to do."""
    return [item["name"] for item in found["items"] if item["required"] and not item["done"]]


def doctor_to_do() -> list[str]:
    """The required items `gmj doctor` says are still to do, from its Finish setup line."""
    doctor = gmj_in_process("doctor")
    assert doctor.exit_code == 0, doctor.output
    [line] = [line.strip() for line in doctor.output.splitlines() if line.strip().startswith("Finish setup:")]
    if line.startswith("Finish setup: done"):
        return []
    return line.removeprefix("Finish setup: to do: ").split(" (optional")[0].split(", ")


def test_a_new_workspaces_checklist_says_what_the_doctor_says(board, no_browser):
    found = checklist(board)

    assert [item["name"] for item in found["items"]] == REQUIRED + ["Email monitor"]
    assert to_do(found) == ["Application answers", "AI option", "Browser automation", "Schedule"]
    assert doctor_to_do() == to_do(found)
    assert found["done"] is False


def test_with_its_problems_fixed_or_new_ones_the_checklist_still_says_what_the_doctor_says(board, workspace,
                                                                                           scheduler, no_browser):
    (workspace / "profile" / "master_profile.yaml").unlink()
    every_answer_given(workspace)
    preferences(workspace, llm={"provider": "none"})
    schedule_installed(scheduler, workspace)

    found = checklist(board)

    assert to_do(found) == ["Fact bank", "Browser automation"]
    assert doctor_to_do() == to_do(found)


def test_each_item_left_to_do_says_how_to_fix_it_and_links_to_its_place_in_preferences(board, workspace,
                                                                                        no_browser):
    (workspace / "profile" / "master_profile.yaml").unlink()

    found = checklist(board)

    items = {item["name"]: item for item in found["items"]}
    assert all(not item["done"] and item["fix"]["how"] for item in items.values())
    assert {name: item["fix"]["section"] for name, item in items.items()} == {
        "Fact bank": None, "Application answers": "answers", "AI option": "ai", "Browser automation": None,
        "Schedule": "schedule", "Email monitor": "secrets"}  # no place on the board fixes the first or the browser
    shown = board.get("/api/preferences").json()
    assert {"answers", "ai", "schedule"} <= {section["key"] for section in shown["sections"]} and shown["secrets"]


def test_the_empty_application_answers_are_listed_in_the_candidates_words(board, workspace, no_browser):
    found = checklist(board)

    [answers] = [item for item in found["items"] if item["name"] == "Application answers"]
    assert "Preferred name" in answers["empty"] and "Are you authorized to work in Brazil?" in answers["empty"]
    assert "Country you live in" not in answers["empty"]  # the example candidate gave it
    assert not any("." in name or "_" in name for name in answers["empty"])  # no names from inside the file
    assert answers["says"].startswith(f"{len(answers['empty'])} Application answers are empty")


@needs_chromium
def test_the_checklist_is_hidden_once_every_required_item_is_done(board, workspace, scheduler):
    every_answer_given(workspace)
    preferences(workspace, llm={"provider": "none"})  # no AI is a choice, not a problem
    schedule_installed(scheduler, workspace)

    found = checklist(board)

    assert found["done"] is True and found["left"] == 0
    [email] = [item for item in found["items"] if not item["done"]]
    assert email["name"] == "Email monitor" and email["required"] is False  # optional: it never keeps it showing
    assert doctor_to_do() == []


def ai_item(board) -> dict:
    [item] = [item for item in checklist(board)["items"] if item["name"] == "AI option"]
    return item


def test_claude_code_signed_in_is_a_working_ai_option(board, tmp_path, monkeypatch, no_browser):
    claude = FakeClaude(tmp_path / "claude", monkeypatch)

    item = ai_item(board)

    assert item["done"] is True and item["fix"] is None
    assert len(claude.calls) == 1  # the doctor's one tool-free call
    assert doctor_to_do() == ["Application answers", "Browser automation", "Schedule"]


def test_claude_code_not_signed_in_says_so_and_links_to_the_ai_option(board, tmp_path, monkeypatch, no_browser):
    FakeClaude(tmp_path / "claude", monkeypatch).reply(NOT_SIGNED_IN)

    item = ai_item(board)

    assert item["done"] is False and "isn't answering" in item["says"] and "isn't signed in" in item["says"]
    assert item["fix"]["section"] == "ai"
    assert "AI option" in doctor_to_do()


def test_an_api_key_is_never_sent_to_the_page(board, workspace, monkeypatch, no_browser):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-the-candidates-own-secret")
    preferences(workspace, llm={"provider": "anthropic"})

    response = board.get("/api/setup")

    assert "sk-ant-the-candidates-own-secret" not in response.text
    assert ai_item(board)["done"] is True


def test_the_email_monitor_is_set_up_once_it_is_on_with_its_address_and_password(board, workspace, monkeypatch,
                                                                                 no_browser):
    preferences(workspace, monitor={"email_enabled": True})

    def email() -> dict:
        [item] = [item for item in checklist(board)["items"] if item["name"] == "Email monitor"]
        return item

    assert email()["done"] is False and email()["says"].startswith("On, but")
    monkeypatch.setenv("IMAP_USER", "candidate@example.com")
    monkeypatch.setenv("IMAP_PASSWORD", "an app password")
    assert email()["done"] is True
    assert "an app password" not in board.get("/api/setup").text
