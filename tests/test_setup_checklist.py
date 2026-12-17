"""Seam 2: the Finish setup checklist, through the board's JSON interface, against the throwaway workspace; and the
same workspace's `gmj doctor`, which computes it with the same checks.

No real browser install, scheduler, Claude Code or network: the schedule is the fake scheduler on PATH, Claude Code is
missing (or the fake), and "the browser isn't installed" is Playwright looking in an empty folder."""
import platform

import pytest
import yaml

from helpers import NOT_SIGNED_IN, FakeClaude, answering, chromium_ok, gmj_in_process


needs_chromium = pytest.mark.skipif(not chromium_ok(), reason="playwright chromium not installed")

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
    """The checklist with every check run now, as "Check again" asks for it: from the page, with its token."""
    response = board.change("/api/setup", {})
    assert response.status_code == 200, response.text
    return response.json()


def shown(board) -> dict:
    """The checklist as opening the board shows it: read, with no token."""
    response = board.get("/api/setup")
    assert response.status_code == 200, response.text
    return response.json()


def item(found: dict, name: str) -> dict:
    [it] = [it for it in found["items"] if it["name"] == name]
    return it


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
    assert to_do(found) == ["AI option", "Browser automation", "Schedule"]  # the example's answers most forms ask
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
    answering(workspace, "identity", city=None)

    found = checklist(board)

    items = {item["name"]: item for item in found["items"]}
    assert all(not item["done"] and item["fix"]["how"] for item in items.values())
    assert {name: item["fix"]["section"] for name, item in items.items()} == {
        "Fact bank": "cv", "Application answers": "answers", "AI option": "ai", "Browser automation": None,
        "Schedule": "schedule", "Email monitor": "email"}  # Your CV fixes the first (cv-import); nothing, the browser
    shown = board.get("/api/preferences").json()
    assert {"answers", "ai", "schedule"} <= {section["key"] for section in shown["sections"]} and shown["secrets"]


def test_the_empty_application_answers_are_listed_in_the_candidates_words(board, workspace, no_browser):
    found = checklist(board)

    [answers] = [item for item in found["items"] if item["name"] == "Application answers"]
    assert "Preferred name" in answers["empty"] and "Are you authorized to work in Brazil?" in answers["empty"]
    assert "Country you live in" not in answers["empty"]  # the example candidate gave it
    assert not any("." in name or "_" in name for name in answers["empty"])  # no names from inside the file
    assert f"{len(answers['empty'])} others are empty" in answers["says"]
    assert "LinkedIn profile address" not in answers["empty"]  # empty, but forms use the one on the CV


def test_an_empty_linkedin_answer_is_listed_only_when_the_cv_has_no_linkedin_either(board, workspace, no_browser):
    fact_bank = workspace / "profile" / "master_profile.yaml"
    profile = yaml.safe_load(fact_bank.read_text(encoding="utf-8"))
    del profile["contact"]["linkedin"]
    fact_bank.write_text(yaml.safe_dump(profile, sort_keys=False, allow_unicode=True), encoding="utf-8")

    [answers] = [item for item in checklist(board)["items"] if item["name"] == "Application answers"]
    assert "LinkedIn profile address" in answers["empty"]
    assert "LinkedIn profile address" not in answers["required_empty"]  # optional: it never keeps the checklist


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


@needs_chromium
def test_the_checklist_is_hidden_while_optional_and_sensitive_answers_are_still_unknown(board, workspace,
                                                                                        scheduler):
    # the example candidate's answers: where they live and their current role are given; their preferred name,
    # links, availability and every sensitive answer are unknown
    preferences(workspace, llm={"provider": "none"})
    schedule_installed(scheduler, workspace)

    found = checklist(board)

    assert found["done"] is True
    answers = item(found, "Application answers")
    assert answers["done"] is True and answers["fix"] is None
    assert {"Preferred name", "Notice period", "Are you authorized to work in Brazil?",
            "Expected compensation"} <= set(answers["empty"])  # still listed, without keeping the checklist here
    assert answers["says"].startswith("Every Application answer most forms ask is filled in.")
    assert doctor_to_do() == []


def test_a_required_answer_left_unknown_keeps_the_application_answers_to_do(board, workspace, no_browser):
    answering(workspace, "identity", city=None, current_title=None)

    answers = item(checklist(board), "Application answers")

    assert answers["done"] is False and answers["fix"]["section"] == "answers"
    assert answers["required_empty"] == ["City", "Current title"]
    assert answers["says"].startswith("2 Application answers most forms ask are empty")
    assert "Application answers" in doctor_to_do()


def test_a_sensitive_answer_is_never_required(board, workspace, no_browser):
    from give_me_jobs import preferences as prefs
    sensitive = [f for f in prefs.ANSWERS if f.sensitive]

    answers = item(checklist(board), "Application answers")

    assert sensitive and not [f for f in sensitive if f.required]
    assert answers["required_empty"] == []


def test_the_doctor_names_each_unknown_answer_in_plain_words(workspace):
    answering(workspace, "identity", city=None)

    doctor = gmj_in_process("doctor")

    listed = [line.strip() for line in doctor.output.splitlines() if line.startswith("     - ")]
    assert "- City (most forms ask it)" in listed and "- Preferred name" in listed
    assert "- Are you authorized to work in Brazil?" in listed
    assert not any("." in line.removesuffix("?") or "_" in line for line in listed)  # no names from inside the file


def ai_item(board) -> dict:
    [item] = [item for item in checklist(board)["items"] if item["name"] == "AI option"]
    return item


def test_claude_code_signed_in_is_a_working_ai_option(board, tmp_path, monkeypatch, no_browser):
    claude = FakeClaude(tmp_path / "claude", monkeypatch)

    item = ai_item(board)

    assert item["done"] is True and item["fix"] is None
    assert len(claude.calls) == 1  # the doctor's one tool-free call
    assert doctor_to_do() == ["Browser automation", "Schedule"]


def test_claude_code_not_signed_in_says_so_and_links_to_the_ai_option(board, tmp_path, monkeypatch, no_browser):
    FakeClaude(tmp_path / "claude", monkeypatch).reply(NOT_SIGNED_IN)

    item = ai_item(board)

    assert item["done"] is False and "isn't answering" in item["says"] and "isn't signed in" in item["says"]
    assert item["fix"]["section"] == "ai"
    assert "AI option" in doctor_to_do()


def test_opening_the_checklist_never_asks_the_ai_or_starts_the_browser(board, tmp_path, monkeypatch, no_browser):
    claude = FakeClaude(tmp_path / "claude", monkeypatch)  # the AI option the workspace chose, signed in

    found = shown(board)  # what any page can ask: a read, with no token

    assert claude.calls == []
    ai, browser = item(found, "AI option"), item(found, "Browser automation")
    assert (ai["done"], ai["checked"], browser["done"], browser["checked"]) == (False, False, False, False)
    assert "not checked yet" in ai["says"] and "not checked yet" in browser["says"]
    assert ai["fix"] is None and browser["fix"] is None  # nothing to fix yet: Check again tells
    assert found["done"] is False and found["unchecked"] == 2
    assert item(found, "Fact bank")["checked"] is True  # the checks that only read files run every time


def test_check_again_runs_every_check_and_the_board_keeps_what_it_found(board, tmp_path, monkeypatch, no_browser):
    claude = FakeClaude(tmp_path / "claude", monkeypatch)

    checked = checklist(board)
    opened = shown(board)

    assert len(claude.calls) == 1  # asked once, by Check again; opening the board again asks nothing
    assert item(checked, "AI option")["done"] is True and item(opened, "AI option")["done"] is True
    assert item(opened, "Browser automation") == item(checked, "Browser automation")
    assert item(opened, "Browser automation")["says"].startswith("The browser the agent fills in application forms "
                                                                 "with isn't installed")
    assert opened["unchecked"] == 0


def test_check_again_needs_the_pages_token(board, tmp_path, monkeypatch, no_browser):
    claude = FakeClaude(tmp_path / "claude", monkeypatch)

    refused = board.http.post("/api/setup", json={}, headers={"Origin": board.server.url.rstrip("/")})

    assert refused.status_code == 403 and claude.calls == []


def test_a_new_ai_option_is_not_checked_until_check_again(board, workspace, tmp_path, monkeypatch, no_browser):
    claude = FakeClaude(tmp_path / "claude", monkeypatch)
    checklist(board)  # Claude Code checked: working
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-a-key")
    preferences(workspace, llm={"provider": "anthropic"})

    ai = item(shown(board), "AI option")

    assert (ai["done"], ai["checked"]) == (False, False) and len(claude.calls) == 1


def test_an_api_key_is_never_sent_to_the_page(board, workspace, monkeypatch, no_browser):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-the-candidates-own-secret")
    preferences(workspace, llm={"provider": "anthropic"})

    response = board.get("/api/setup")

    assert "sk-ant-the-candidates-own-secret" not in response.text
    assert ai_item(board)["done"] is True


def test_the_email_monitor_is_turned_on_in_the_preferences_its_item_links_to(board, workspace, no_browser):
    off = item(shown(board), "Email monitor")
    [section] = [s for s in board.get("/api/preferences").json()["sections"] if s["key"] == off["fix"]["section"]]

    saved = board.change("/api/preferences", {"changes": {section["key"]: {"enabled": True}}})

    assert saved.status_code == 200, saved.text
    assert section["name"] == "Email monitor" and [f["key"] for f in section["fields"]] == ["enabled"]
    local = yaml.safe_load((workspace / "config" / "settings.local.yaml").read_text(encoding="utf-8"))
    assert local["monitor"]["email_enabled"] is True
    on = item(shown(board), "Email monitor")
    assert on["says"].startswith("On, but") and on["fix"]["section"] == "secrets"
    assert not [text for text in (off["fix"]["how"], on["fix"]["how"]) if "email_enabled" in text or ":" in text]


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


# board-design 01: the one-line Finish setup: how many steps are left, the next one, and those not checked yet apart
def marks(found: dict) -> dict:
    """How many of each mark the list shows, as the page marks the items."""
    def mark(item):
        return ("Done" if item["done"] else "Not checked" if not item["checked"] else
                "To do" if item["required"] else "Optional")
    counted: dict = {}
    for it in found["items"]:
        counted[mark(it)] = counted.get(mark(it), 0) + 1
    return counted


def test_steps_not_checked_yet_are_counted_apart_from_the_steps_left(board, tmp_path, monkeypatch, no_browser):
    FakeClaude(tmp_path / "claude", monkeypatch)  # signed in, but not asked until Check again

    found = shown(board)

    assert (found["left"], found["unchecked"], found["next"]) == (1, 2, "Schedule")
    assert marks(found) == {"Done": 2, "Not checked": 2, "To do": 1, "Optional": 1}
    assert found["done"] is False


def test_the_next_step_is_the_first_required_one_left_once_everything_is_checked(board, tmp_path, monkeypatch,
                                                                                 no_browser):
    FakeClaude(tmp_path / "claude", monkeypatch)

    found = checklist(board)

    assert (found["left"], found["unchecked"], found["next"]) == (2, 0, "Browser automation")
    assert marks(found)["To do"] == 2
    assert item(found, "Schedule")["fix"]["link"] == "Schedule in Preferences"


def test_with_only_unchecked_steps_there_is_no_next_step_and_setup_isnt_finished(board, workspace, scheduler,
                                                                                tmp_path, monkeypatch, no_browser):
    FakeClaude(tmp_path / "claude", monkeypatch)
    schedule_installed(scheduler, workspace)

    found = shown(board)

    assert (found["left"], found["unchecked"], found["next"], found["done"]) == (0, 2, None, False)


def test_an_optional_step_is_never_left_nor_the_next(board, workspace, scheduler, tmp_path, monkeypatch, no_browser):
    FakeClaude(tmp_path / "claude", monkeypatch)
    schedule_installed(scheduler, workspace)

    found = checklist(board)  # only the browser left; the email monitor, optional, is off

    assert (found["left"], found["next"]) == (1, "Browser automation")
    assert marks(found) == {"Done": 4, "To do": 1, "Optional": 1}


# board-design 07: only answers the agent uses count
def test_an_answer_nothing_reads_is_never_listed_as_empty(board, workspace, no_browser):
    answering(workspace, "identity", shoe_size=None, city=None)
    answering(workspace, "hobbies", chess=None)

    answers = item(checklist(board), "Application answers")

    assert "Shoe size" not in answers["empty"] and "Chess" not in answers["empty"]
    assert "City" in answers["empty"] and answers["required_empty"] == ["City"]
    assert answers["says"].startswith("1 Application answer most forms ask is empty (City)")


def test_the_doctor_names_each_answer_nothing_reads_once_as_not_used(workspace):
    answering(workspace, "identity", shoe_size=None)
    answering(workspace, "hobbies", chess="Yes", piano=None)

    doctor = gmj_in_process("doctor")

    lines = doctor.output.splitlines()
    listed = [line.strip() for line in lines if line.startswith("     - ")]
    assert not any("Shoe size" in line or "Chess" in line or "Piano" in line for line in listed)  # never missing
    [unused] = [line.strip() for line in lines if "not used by the agent" in line]
    assert unused == "In your answers file, but not used by the agent (nothing reads them): Chess, Piano, Shoe size"
    assert doctor.output.count("Shoe size") == 1
    line = next(line for line in lines if line.strip().startswith("Application answers:"))
    count = int(line.split("ok, ")[1].split(" others")[0]) if "ok, " in line else None
    assert count == len(listed)  # the doctor's count is the answers it lists: only answers in use
