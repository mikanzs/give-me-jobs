"""The Application answers on the Preferences page: the Candidate reads and sets every answer, sensitive ones are
marked and never suggested, and saving writes only the Candidate's personal answers file.
Seam 2: the board's JSON interface, in-process, against a throwaway workspace with the fictional example candidate."""
import ast
import re
from pathlib import Path

import pytest
import yaml

ANSWERS_FILE = "profile/application_answers.yaml"


def _answers(board) -> dict:
    """The Application answers section of the Preferences page, by field."""
    response = board.get("/api/preferences")
    assert response.status_code == 200, response.text
    section = next(s for s in response.json()["sections"] if s["key"] == "answers")
    assert section["name"] == "Application answers"
    return {f["key"]: f for f in section["fields"]}


def _values(board) -> dict:
    return {key: f["value"] for key, f in _answers(board).items()}


EXAMPLE = {  # the fictional example candidate's Application answers, as profile.example holds them
    "identity.preferred_name": None, "identity.pronouns": None, "identity.country": "Brazil", "identity.state": "Paraná",
    "identity.city": "Curitiba", "identity.timezone": "America/Sao_Paulo (UTC-3)",
    "identity.current_company": "Arara Pagamentos", "identity.current_title": "Senior Product Manager",
    "identity.years_pm_experience": None, "identity.english_level": "Fluent", "identity.portuguese_level": "Native",
    "identity.spanish_level": "Intermediate", "identity.linkedin_url": None, "identity.github_url": None,
    "identity.portfolio_url": None,
    "work_eligibility.authorized_to_work_in_brazil": None, "work_eligibility.requires_sponsorship_for_brazil": None,
    "work_eligibility.requires_sponsorship_us_uk_eu": None, "work_eligibility.nationality": None,
    "work_eligibility.willing_to_relocate": None, "work_eligibility.open_to_contractor_pj": None,
    "work_eligibility.has_cnpj": None, "work_eligibility.open_to_eor": None, "work_eligibility.willing_to_travel": None,
    "compensation.expected_text": None, "compensation.brl_expected_text": None, "compensation.currency": None,
    "compensation.expected_min": None, "compensation.expected_target": None,
    "availability.notice_period": None, "availability.earliest_start": None, "availability.hours_overlap": None,
    "consents.accept_privacy_policy_to_apply": None,
    "licences_and_certifications": [], "approved_answers": [],
}


def _dotted(node: dict, path: str = "") -> list[str]:
    """Every answer of an answers file, by dotted key; a set of answers by question or licence counts as one."""
    keys = []
    for k, v in node.items():
        key = f"{path}.{k}" if path else k
        keys += _dotted(v, key) if isinstance(v, dict) and v and not path else [key]
    return keys


def test_the_preferences_page_shows_every_application_answer_and_unknown_ones_stay_unknown(workspace, board):
    shown = _values(board)

    assert shown == EXAMPLE
    section = next(s for s in board.get("/api/preferences").json()["sections"] if s["key"] == "answers")
    assert section["note"] == ("Saved only in your Application answers file (profile/application_answers.yaml), on "
                               "this computer: it is never committed. An empty answer is unknown: a form that asks "
                               "it waits for you instead of being guessed.")
    every = yaml.safe_load((workspace / ANSWERS_FILE).read_text(encoding="utf-8"))
    assert sorted(shown) == sorted(_dotted(every))  # every answer the file holds, none left out


def _save(board, answers: dict):
    """A change to the Application answers saved from the Preferences page, as the page sends it."""
    return board.http.post("/api/preferences", json={"changes": {"answers": answers}},
                           headers={"Origin": board.server.url.rstrip("/"), "X-Board-Token": board.token()})


def _files(workspace) -> dict:
    """Every file of the workspace's configuration and profile, with its bytes."""
    return {p.relative_to(workspace).as_posix(): p.read_bytes()
            for folder in ("config", "profile") for p in sorted((workspace / folder).rglob("*")) if p.is_file()}


def test_saving_answers_writes_only_the_personal_answers_file(workspace, board):
    before = _files(workspace)

    response = _save(board, {"identity.preferred_name": "Bia", "identity.years_pm_experience": "7",
                             "work_eligibility.authorized_to_work_in_brazil": True,
                             "work_eligibility.willing_to_relocate": False,
                             "compensation.expected_text": " USD 5,000 a month, as a contractor "})

    assert response.status_code == 200, response.text
    after = _files(workspace)
    assert [f for f in after if after[f] != before.get(f)] == [ANSWERS_FILE]
    assert sorted(after) == sorted(before)  # no Preferences file appears, the shared defaults stay as they were
    expected = yaml.safe_load(before[ANSWERS_FILE])
    expected["identity"].update(preferred_name="Bia", years_pm_experience=7)
    expected["work_eligibility"].update(authorized_to_work_in_brazil=True, willing_to_relocate=False)
    expected["compensation"]["expected_text"] = "USD 5,000 a month, as a contractor"
    assert yaml.safe_load(after[ANSWERS_FILE]) == expected  # every other answer as it was: unknown ones unknown
    assert after[ANSWERS_FILE].decode("utf-8").startswith(
        "# Application answers of the FICTIONAL example candidate")  # the file's own opening notes stay
    for shown in ({f["key"]: f["value"] for s in response.json()["preferences"]["sections"] if s["key"] == "answers"
                   for f in s["fields"]}, _values(board)):
        assert shown == {**EXAMPLE, "identity.preferred_name": "Bia", "identity.years_pm_experience": 7,
                         "work_eligibility.authorized_to_work_in_brazil": True,
                         "work_eligibility.willing_to_relocate": False,
                         "compensation.expected_text": "USD 5,000 a month, as a contractor"}


TYPED = {  # an answer typed for every one-line Application answer
    "identity.preferred_name": "Bia", "identity.pronouns": "she/her", "identity.country": "Brazil",
    "identity.state": "Santa Catarina",
    "identity.city": "Florianópolis", "identity.timezone": "America/Sao_Paulo (UTC-3)",
    "identity.current_company": "Arara Pagamentos", "identity.current_title": "Senior Product Manager",
    "identity.years_pm_experience": 9, "identity.english_level": "Advanced", "identity.portuguese_level": "Native",
    "identity.spanish_level": "Basic", "identity.linkedin_url": "https://www.linkedin.com/in/example-candidate",
    "identity.github_url": "https://github.com/example-candidate",
    "identity.portfolio_url": "https://example.com/portfolio",
    "work_eligibility.authorized_to_work_in_brazil": True, "work_eligibility.requires_sponsorship_for_brazil": False,
    "work_eligibility.requires_sponsorship_us_uk_eu": True, "work_eligibility.nationality": "Brazilian",
    "work_eligibility.willing_to_relocate": False, "work_eligibility.open_to_contractor_pj": True,
    "work_eligibility.has_cnpj": False, "work_eligibility.open_to_eor": True, "work_eligibility.willing_to_travel": True,
    "compensation.expected_text": "USD 6,000 a month", "compensation.brl_expected_text": "R$ 25.000 por mês",
    "compensation.currency": "USD", "compensation.expected_min": 60000, "compensation.expected_target": 75000,
    "availability.notice_period": "30 days", "availability.earliest_start": "2027-01-10",
    "availability.hours_overlap": "Yes, 4 hours with US Eastern", "consents.accept_privacy_policy_to_apply": True,
}


def _file(workspace) -> dict:
    return yaml.safe_load((workspace / ANSWERS_FILE).read_text(encoding="utf-8"))


def test_every_answer_can_be_set_and_the_next_run_uses_it(workspace, board):
    response = _save(board, TYPED)

    assert response.status_code == 200, response.text
    assert _values(board) == {**EXAMPLE, **TYPED}
    saved = _file(workspace)
    assert {f"{section}.{name}": value for section, names in saved.items() if isinstance(names, dict)
            for name, value in names.items()} == TYPED
    from helpers import PAYMENTS_PM, posted, reloaded
    ats = posted(reloaded(workspace), PAYMENTS_PM + "\n- You must be authorized to work in Brazil.")
    authorization = next(i for i in ats["checks"]["knockout"]["items"] if i["kind"] == "work_authorization")
    assert (authorization["status"], authorization["answer"]) == ("pass", "Yes")


def test_an_answer_emptied_on_the_page_is_unknown_again(workspace, board):
    assert _save(board, TYPED).status_code == 200

    response = _save(board, {"identity.city": "", "identity.state": "   ", "identity.years_pm_experience": "",
                             "work_eligibility.authorized_to_work_in_brazil": None,
                             "compensation.expected_text": None})

    assert response.status_code == 200, response.text
    assert _values(board) == {**EXAMPLE, **TYPED, "identity.city": None, "identity.state": None,
                              "identity.years_pm_experience": None,
                              "work_eligibility.authorized_to_work_in_brazil": None,
                              "compensation.expected_text": None}
    saved = _file(workspace)
    assert (saved["identity"]["city"], saved["identity"]["state"], saved["identity"]["years_pm_experience"],
            saved["work_eligibility"]["authorized_to_work_in_brazil"], saved["compensation"]["expected_text"]) == (
        None, None, None, None, None)


def test_licences_and_answers_to_specific_questions_can_be_set_and_sensitive_questions_are_marked(workspace, board):
    response = _save(board, {
        "licences_and_certifications": [{"name": " PMP ", "holds": False}, {"name": "CSPO", "holds": True}],
        "approved_answers": [{"question": "Do you require visa sponsorship to work in Canada?", "answer": "Yes"},
                             {"question": " How did you hear about us? ", "answer": " A friend told me.\nThen I "
                                                                                    "read your blog. "}]})

    assert response.status_code == 200, response.text
    shown = _answers(board)
    assert shown["licences_and_certifications"]["value"] == [{"name": "PMP", "holds": False},
                                                             {"name": "CSPO", "holds": True}]
    assert shown["approved_answers"]["value"] == [
        {"question": "Do you require visa sponsorship to work in Canada?", "answer": "Yes"},
        {"question": "How did you hear about us?", "answer": "A friend told me.\nThen I read your blog."}]
    assert shown["approved_answers"]["sensitive_questions"] == ["Do you require visa sponsorship to work in Canada?"]
    saved = _file(workspace)
    assert saved["licences_and_certifications"] == {"PMP": False, "CSPO": True}
    assert saved["approved_answers"] == {"Do you require visa sponsorship to work in Canada?": "Yes",
                                         "How did you hear about us?": "A friend told me.\nThen I read your blog."}
    from helpers import PAYMENTS_PM, posted, reloaded
    ats = posted(reloaded(workspace), PAYMENTS_PM + "\n- PMP certification required.")
    licence = next(i for i in ats["checks"]["knockout"]["items"] if i["kind"] == "licence_or_certification")
    assert (licence["status"], licence["answer"]) == ("fail", "No")

    assert _save(board, {"licences_and_certifications": [], "approved_answers": []}).status_code == 200
    assert (_values(board)["licences_and_certifications"], _values(board)["approved_answers"]) == ([], [])
    assert (_file(workspace)["licences_and_certifications"], _file(workspace)["approved_answers"]) == ({}, {})


SENSITIVE = {"work_eligibility.authorized_to_work_in_brazil", "work_eligibility.requires_sponsorship_for_brazil",
             "work_eligibility.requires_sponsorship_us_uk_eu", "work_eligibility.nationality",
             "work_eligibility.willing_to_relocate", "work_eligibility.open_to_contractor_pj",
             "work_eligibility.has_cnpj", "work_eligibility.open_to_eor", "work_eligibility.willing_to_travel",
             "compensation.expected_text", "compensation.brl_expected_text", "compensation.currency",
             "compensation.expected_min", "compensation.expected_target",
             "consents.accept_privacy_policy_to_apply"}
SUGGESTION = re.compile(r"such as|for example|e\.g\.|like |default|usually|most people|typical", re.IGNORECASE)


def test_sensitive_answers_are_marked_and_have_no_default_or_suggestion(workspace, board):
    shown = _answers(board)

    assert {key for key, f in shown.items() if f["sensitive"]} == SENSITIVE
    for key in SENSITIVE:
        field = shown[key]
        assert field["value"] is None, key  # unknown in the example: nothing filled in for the Candidate
        assert set(field) <= {"key", "label", "kind", "value", "help", "group", "sensitive", "required", "short"}, key
        assert field["required"] is False, key  # left unknown, a form asking it waits for the Candidate
        assert not SUGGESTION.search(field.get("help", "")), key  # and no value hinted at in its words


def test_without_an_answers_file_every_answer_is_unknown_and_saving_one_creates_the_file_with_just_it(workspace,
                                                                                                     board):
    (workspace / ANSWERS_FILE).unlink()

    assert _values(board) == {key: [] if isinstance(value, list) else None for key, value in EXAMPLE.items()}
    response = _save(board, {"availability.notice_period": "30 days"})

    assert response.status_code == 200, response.text
    assert _file(workspace) == {"availability": {"notice_period": "30 days"}}
    assert (workspace / ANSWERS_FILE).read_text(encoding="utf-8").startswith("# Your Application answers")
    assert _values(board) == {**{key: [] if isinstance(value, list) else None for key, value in EXAMPLE.items()},
                              "availability.notice_period": "30 days"}


def test_answers_written_by_hand_that_are_not_text_are_shown_as_written(workspace, board):
    from helpers import answering
    answering(workspace, "availability", earliest_start=__import__("datetime").date(2027, 1, 10), notice_period=30,
              hours_overlap=True)

    shown = _values(board)

    assert (shown["availability.earliest_start"], shown["availability.notice_period"],
            shown["availability.hours_overlap"]) == ("2027-01-10", "30", "Yes")


REFUSED = {  # an answer the Preferences page refuses -> the plain reason it gives
    "a yes or no answer in words": ({"work_eligibility.willing_to_relocate": "maybe"},
                                    "Are you willing to relocate?: choose yes, no, or not answered yet."),
    "years in words": ({"identity.years_pm_experience": "ten"},
                       "Years of experience in product: enter a whole number of years from 0 to 60, or leave it "
                       "empty."),
    "negative years": ({"identity.years_pm_experience": -1},
                       "Years of experience in product: enter a whole number of years from 0 to 60, or leave it "
                       "empty."),
    "an answer over two lines": ({"identity.city": "Curitiba\nParaná"}, "City: keep your answer on one line."),
    "a very long answer": ({"compensation.expected_text": "x" * 301},
                           "Expected compensation: keep your answer under 300 characters."),
    "an answer that isn't text": ({"identity.city": ["Curitiba"]}, "City: type your answer, or leave it empty."),
    "a licence without its name": ({"licences_and_certifications": [{"name": " ", "holds": True}]},
                                   "Licences and certifications: give each one its name, and say whether you hold "
                                   "it."),
    "a licence not said to be held or not": ({"licences_and_certifications": [{"name": "PMP", "holds": None}]},
                                             "Licences and certifications: give each one its name, and say whether "
                                             "you hold it."),
    "a question without its answer": ({"approved_answers": [{"question": "Why us?", "answer": "  "}]},
                                      "Answers to specific questions: give each question its answer, or remove it."),
    "an amount in words": ({"compensation.expected_min": "sixty thousand"},
                           "Minimum expected compensation: enter a whole number per year, without dots or commas, or "
                           "leave it empty."),
    "a currency in words": ({"compensation.currency": "dollars"},
                            "Currency: enter its three-letter code, or leave it empty."),
    "a web address without its start": ({"identity.github_url": "github.com/example-candidate"},
                                        "GitHub address: enter the whole address as your browser shows it (it starts "
                                        "with https), or leave it empty."),
    "an answer the agent doesn't have": ({"identity.shoe_size": "38"}, "The Preferences page can't change this."),
    "a part of the file at once": ({"identity": {"city": "Curitiba"}}, "The Preferences page can't change this."),
}


@pytest.mark.parametrize("change", REFUSED)
def test_an_invalid_answer_is_refused_with_a_plain_reason_and_nothing_is_saved(workspace, board, change):
    answers, reason = REFUSED[change]
    before, shown = _files(workspace), _answers(board)

    response = _save(board, {"identity.preferred_name": "Bia", **answers})

    assert (response.status_code, response.json()["error"]) == (400, reason)
    assert _files(workspace) == before and _answers(board) == shown


def test_answers_are_never_saved_into_the_fictional_example_candidates_folder(workspace, board):
    import shutil
    shutil.copytree(workspace / "profile", workspace / "profile.example")
    (workspace / "config" / "settings.local.yaml").write_text(
        "paths:\n  answers: profile.example/application_answers.yaml\n", encoding="utf-8")
    before = _files(workspace)
    example = (workspace / "profile.example" / "application_answers.yaml").read_bytes()

    response = _save(board, {"identity.preferred_name": "Bia"})

    assert response.status_code == 400
    assert "fictional example candidate" in response.json()["error"]
    assert _files(workspace) == before
    assert (workspace / "profile.example" / "application_answers.yaml").read_bytes() == example


def test_an_answer_to_a_specific_question_saved_here_is_offered_on_a_blocked_card_unless_it_is_sensitive(
        app, sample_jobs, board):
    from helpers import job_of
    app.ingest([j for j in sample_jobs if j.company == "Acme AI"])
    app.evaluate()
    uid = job_of(app, "Acme AI")["uid"]
    for question in ("What is your notice period?", "What are your salary expectations?"):
        app.tracker.add_question(uid, question, "text", [], "not answered in application_answers.yaml")
    app.tracker.update_job(uid, stage="blocked", notes="2 question(s) need your answer")

    assert _save(board, {"approved_answers": [
        {"question": "What is your notice period?", "answer": "30 days"},
        {"question": "What are your salary expectations?", "answer": "USD 6,000 a month"}]}).status_code == 200

    response = board.get(f"/api/cards/{board.card('Acme AI')[1]['key']}")
    shown = {q["question"]: q for q in response.json()["questions"]}
    assert (shown["What is your notice period?"]["sensitive"], shown["What is your notice period?"]["suggested"]) == (
        False, "30 days")
    assert shown["What are your salary expectations?"]["sensitive"] is True
    assert "suggested" not in shown["What are your salary expectations?"]  # sensitive: decided again, deliberately


# ---------------------------------------------------------------- board-design 07: every answer offered is used
def _read_by_form_filling() -> set[str]:
    """Every Application answer form filling reads, by dotted key: each `_a(ctx, "<section>.<name>")` in its rules,
    the only way a rule reads an answer."""
    from give_me_jobs.apply import fields
    tree = ast.parse(Path(fields.__file__).read_text(encoding="utf-8"))
    reads = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "_a"]
    assert reads and all(isinstance(n.args[1], ast.Constant) for n in reads)  # each read names its answer
    outside = [n for f in tree.body if isinstance(f, ast.FunctionDef) and f.name != "_a" for n in ast.walk(f)
               if isinstance(n, ast.Attribute) and n.attr == "answers"]
    assert not outside  # no rule reads the answers but through `_a`
    return {n.args[1].value for n in reads}


READ_ELSEWHERE = {  # answers offered on the page that forms get another way
    "approved_answers": "every form asking the same question (Context.approved)",
    "licences_and_certifications": "the Knockout check (checks.py)",
}


def test_form_filling_reads_exactly_the_answers_the_preferences_page_offers(board):
    offered = set(_answers(board))

    assert _read_by_form_filling() == offered - set(READ_ELSEWHERE)
    from give_me_jobs import checks
    assert '"licences_and_certifications"' in Path(checks.__file__).read_text(encoding="utf-8")


def test_the_six_answers_nothing_read_before_are_offered_optional_and_the_sensitive_ones_marked(board):
    shown = _answers(board)

    new = {"identity.pronouns": ("About you", False), "work_eligibility.has_cnpj": ("Work eligibility", True),
           "work_eligibility.open_to_eor": ("Work eligibility", True),
           "work_eligibility.willing_to_travel": ("Work eligibility", True),
           "compensation.expected_min": ("Compensation", True), "compensation.expected_target": ("Compensation", True),
           "compensation.currency": ("Compensation", True)}
    assert {key: (shown[key]["group"], shown[key]["sensitive"]) for key in new} == new
    assert not [key for key in new if shown[key]["required"]]  # none keeps setup from being finished
    assert {key: shown[key]["kind"] for key in new} == {
        "identity.pronouns": "answer", "work_eligibility.has_cnpj": "yes_no", "work_eligibility.open_to_eor": "yes_no",
        "work_eligibility.willing_to_travel": "yes_no", "compensation.expected_min": "amount",
        "compensation.expected_target": "amount", "compensation.currency": "currency"}


def test_each_answer_has_the_control_for_its_kind(board):
    shown = _answers(board)

    levels = ["Basic", "Intermediate", "Advanced", "Fluent", "Native"]
    for key in ("identity.english_level", "identity.portuguese_level", "identity.spanish_level"):
        assert (shown[key]["kind"], [o["label"] for o in shown[key]["options"]]) == ("level", levels), key
    for key in ("identity.linkedin_url", "identity.github_url", "identity.portfolio_url"):
        assert shown[key]["kind"] == "web_address", key
    assert shown["identity.years_pm_experience"]["kind"] == "years"
    short = {key for key, f in shown.items() if f.get("short")}
    assert {"identity.country", "identity.state", "identity.city", "identity.timezone", "identity.english_level",
            "identity.portuguese_level", "identity.spanish_level", "identity.years_pm_experience"} <= short
    assert "approved_answers" not in short and "availability.hours_overlap" not in short


def test_a_language_level_written_outside_the_list_is_kept(workspace, board):
    from helpers import answering
    answering(workspace, "identity", spanish_level="Conversational (B2)")

    assert _values(board)["identity.spanish_level"] == "Conversational (B2)"
    assert _save(board, {"identity.city": "Londrina"}).status_code == 200
    assert _file(workspace)["identity"]["spanish_level"] == "Conversational (B2)"
