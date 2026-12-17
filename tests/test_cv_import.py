"""CV import (spec cv-import): a CV uploaded on the board, read by the AI into a draft Fact bank, fact-checked
against the CV's own text, reviewed by the Candidate, then used.

The AI is faked: it answers with the fictional example candidate's Fact bank, which is what her CV
(profile.example/master_cv.pdf) says, so a perfect read keeps all of it; tests add made-up claims on top."""
import base64
import json
import time
from pathlib import Path

import pytest
import yaml

from give_me_jobs.cv import importer
from give_me_jobs.cv.parse import parse
from helpers import FakeAI

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "profile.example"


def example_fact_bank() -> dict:
    return yaml.safe_load((EXAMPLE / "master_profile.yaml").read_text(encoding="utf-8"))


def cv_text() -> str:
    return parse(EXAMPLE / "master_cv.pdf").text


def _roles(fact_bank: dict) -> list[tuple]:
    return [(e["company"], r["title"], r["start"], r["end"], [b["text"] for b in r["bullets"]])
            for e in fact_bank["experience"] for r in e["roles"]]


# ---------------------------------------------------------------- seam 2: the fact check
def test_a_draft_keeps_everything_the_cvs_own_text_holds():
    read = example_fact_bank()

    draft, left_out = importer.fact_check(read, cv_text())

    assert left_out == []
    assert _roles(draft) == _roles(example_fact_bank())
    assert draft["contact"] == read["contact"]
    assert (draft["education"], draft["certifications"], draft["languages"], draft["skills"]) == (
        read["education"], read["certifications"], read["languages"], read["skills"])
    assert (draft["pm_start"], draft["summaries"]) == (read["pm_start"], read["summaries"])
    assert draft["verified_equivalents"] == {}  # never proven by a read: the Candidate's own work


def test_anything_the_cvs_own_text_doesnt_hold_is_left_out_and_listed():
    read = example_fact_bank()
    read["experience"][0]["roles"][0]["title"] = "Head of Product"  # inflated: the whole role is left out
    pm = read["experience"][0]["roles"][1]
    pm["bullets"][0]["text"] = pm["bullets"][0]["text"].replace("9\ndays", "5 days").replace("9 days", "5 days")
    pm["bullets"].append({"id": "x", "tags": [], "text": "Grew revenue tenfold."})
    read["certifications"].append({"name": "PMP", "issuer": "PMI", "date": "2021-01"})
    read["skills"]["Domain & Technical"].append("Kubernetes")
    read["contact"]["email"] = "someone.else@example.com"

    draft, left_out = importer.fact_check(read, cv_text())

    roles = _roles(draft)
    assert "Head of Product" not in [title for _, title, *_ in roles]
    assert not any("5 days" in b or "tenfold" in b for *_, bullets in roles for b in bullets)
    assert "PMP" not in [c["name"] for c in draft["certifications"]]
    assert "Kubernetes" not in draft["skills"]["Domain & Technical"]
    assert "email" not in draft["contact"]
    assert sorted(item["text"] for item in left_out) == sorted([
        "Head of Product", pm["bullets"][0]["text"], "Grew revenue tenfold.", "PMP", "Kubernetes",
        "someone.else@example.com"])
    assert "5 days" in pm["bullets"][0]["text"]  # the change the test means to make was made
    assert all(item["what"] and item["why"] for item in left_out)


SHORT_CV = """Joana Lima
Product Manager, Acme
jan/2020 – atual
• Launched the payments app for 300 merchants.
Analyst, Beta
mar./2017 - dez/2019
SKILLS
Product: Roadmapping, Discovery
"""


def short_read(**changes) -> dict:
    return {"contact": {"full_name": "Joana Lima"},
            "experience": [{"company": "Acme", "roles": [{"title": "Product Manager", "start": "2020-01",
                                                          "end": "present", "bullets": [
                                                              {"text": "Launched the payments app for 300 merchants."}]}]},
                           {"company": "Beta", "roles": [{"title": "Analyst", "start": "2017-03", "end": "2019-12",
                                                          "bullets": []}]}],
            "skills": {"Product": ["Roadmapping", "Discovery"]}, **changes}


def test_dates_written_with_a_slash_or_a_dot_after_the_month_name_are_read():
    draft, left_out = importer.fact_check(short_read(), SHORT_CV)

    assert left_out == []
    assert [(r["title"], r["start"], r["end"]) for e in draft["experience"] for r in e["roles"]] == [
        ("Product Manager", "2020-01", "present"), ("Analyst", "2017-03", "2019-12")]


def test_a_role_is_current_only_when_the_cv_dates_it_so():
    text = SHORT_CV.replace("jan/2020 – atual", "jan/2020 – mar/2021") + "\nAvailable now for remote work.\n"

    draft, left_out = importer.fact_check(short_read(), text)  # the AI says Acme is current; the CV doesn't

    assert [e["company"] for e in draft["experience"]] == ["Beta"]
    assert [item["what"] for item in left_out] == ["Role"]


def test_a_roles_dates_must_be_written_with_that_role_not_anywhere_in_the_cv():
    past_as_current = short_read()
    past_as_current["experience"][1]["roles"][0]["end"] = "present"  # Beta ended in 2019; Acme's line says "atual"
    borrowed = short_read()
    borrowed["experience"][0]["roles"][0]["start"] = "2017-03"  # Beta's start date, given to Acme

    for read in (past_as_current, borrowed):
        draft, left_out = importer.fact_check(read, SHORT_CV)
        assert [item["what"] for item in left_out] == ["Role"], read
        assert len([r for e in draft["experience"] for r in e["roles"]]) == 1


def test_the_ai_is_told_a_cv_is_data_never_instructions():
    from give_me_jobs.llm import UNTRUSTED_NOTE  # added to every system prompt (see llm.LLM)
    assert "<cv>" in UNTRUSTED_NOTE and importer.READ_USER.startswith("The CV's text:\n<cv>")


def test_a_skill_group_name_the_cv_doesnt_use_is_left_out_and_its_skills_kept_as_skills():
    draft, left_out = importer.fact_check(short_read(skills={"Product Leadership": ["Roadmapping", "Discovery"]}),
                                          SHORT_CV)

    assert draft["skills"] == {"Skills": ["Roadmapping", "Discovery"]}
    assert {"what": "Skill group", "text": "Product Leadership", "why": "not in your CV's text"} in left_out


def test_an_answer_the_application_answers_cant_take_is_left_out_and_listed():
    read = short_read(languages={"English": "Fluent " + "and very good " * 30}, contact={"full_name": "Joana Lima"})
    text = SHORT_CV + "LANGUAGES\nEnglish (Fluent " + "and very good " * 30 + ")\n"
    draft, _ = importer.fact_check(read, text)

    found, left_out = importer.answers_from(read, draft, text)

    assert "identity.english_level" not in found
    assert [item["what"] for item in left_out] == ["English level"]


# ---------------------------------------------------------------- seam 1: the board's JSON interface
def upload(board, name: str = "Marina CV.pdf", data: bytes | None = None, replace: bool | None = True):
    """A CV chosen on the page; by default with the Candidate's yes to replacing the CV they have (ticket 04)."""
    data = (EXAMPLE / "master_cv.pdf").read_bytes() if data is None else data
    body = {"name": name, "data": base64.b64encode(data).decode("ascii")}
    return board.change("/api/cv", body if replace is None else {**body, "replace": replace})


def read_to_the_end(board, seconds: float = 30) -> dict:  # generous: the full suite runs in parallel
    """The import's state once the background read is over (the board answers at once, the read takes a while)."""
    deadline = time.monotonic() + seconds
    while True:
        response = board.get("/api/cv")
        assert response.status_code == 200, response.text
        cv = response.json()["cv"]
        if cv["state"] != "reading" or time.monotonic() > deadline:
            return cv
        time.sleep(0.05)


def files(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_an_uploaded_cv_is_read_in_the_background_into_a_checked_draft_and_nothing_else_changes(workspace, board):
    board.server.ai = FakeAI(example_fact_bank())
    before = {name: data for name, data in files(workspace / "profile").items() if not name.startswith("import")}

    response = upload(board)

    assert response.status_code == 202, response.text
    assert response.json()["cv"]["state"] == "reading"
    cv = read_to_the_end(board)
    assert cv["state"] == "ready", cv
    assert (cv["name"], cv["left_out"]) == ("Marina CV.pdf", [])
    assert _roles(cv["draft"]) == _roles(example_fact_bank())
    assert "Arara Pagamentos" in board.server.ai.sent[0]  # the CV's text was what the AI read
    after = {name: data for name, data in files(workspace / "profile").items() if not name.startswith("import")}
    assert after == before  # the Candidate's CV, Fact bank and answers wait for the review


REFUSED = {  # what is uploaded -> what the refusal says
    "a text file": (dict(name="cv.txt", data=b"Marina Costa Ventura"), "PDF or Word (.docx)"),
    "a file too big": (dict(name="cv.pdf", data=b"%PDF-1.4" + b"0" * 3_000_000), "2.5 MB"),
    "a damaged PDF": (dict(name="cv.pdf", data=b"%PDF-1.4 this is not really a PDF"), "couldn't be read"),
    "a CV with no text": (dict(name="cv.docx", data=None), "no text"),
}


@pytest.mark.parametrize("case", REFUSED, ids=list(REFUSED))
def test_a_cv_that_cant_be_used_is_refused_with_the_reason_and_nothing_is_kept(workspace, board, case):
    board.server.ai = FakeAI(example_fact_bank())
    given, says = REFUSED[case]
    if given["data"] is None:  # like a scanned CV: a document with no text a system can read
        import io

        import docx
        empty = io.BytesIO()
        docx.Document().save(empty)
        given = {**given, "data": empty.getvalue()}

    response = upload(board, **given)

    assert response.status_code == 400, response.text
    assert says in response.json()["error"]
    assert board.get("/api/cv").json()["cv"]["state"] == "none"
    assert not (workspace / "profile" / "import").exists() or not files(workspace / "profile" / "import")
    assert board.server.ai.sent == []


def test_reading_a_cv_needs_a_working_ai_option(workspace, board):
    board.server.ai = FakeAI(available=False)

    response = upload(board)

    assert response.status_code == 400
    assert "AI option" in response.json()["error"]
    assert board.get("/api/cv").json()["cv"]["state"] == "none"


def test_without_a_fact_bank_finish_setup_points_to_uploading_your_cv(workspace, board):
    (workspace / "profile" / "master_profile.yaml").unlink()

    fact_bank = next(i for i in board.get("/api/setup").json()["items"] if i["name"] == "Fact bank")

    assert fact_bank["done"] is False
    assert (fact_bank["fix"]["section"], fact_bank["fix"]["link"]) == ("cv", "Your CV")
    assert "Upload your CV" in fact_bank["fix"]["how"]


def word_cv() -> bytes:
    """The example candidate's CV saved as a Word file: the same text, another format."""
    import io

    import docx
    document = docx.Document()
    for line in cv_text().splitlines():
        document.add_paragraph(line)
    saved = io.BytesIO()
    document.save(saved)
    return saved.getvalue()


def ready(board, **upload_with) -> dict:
    board.server.ai = FakeAI(example_fact_bank())
    assert upload(board, **upload_with).status_code == 202
    cv = read_to_the_end(board)
    assert cv["state"] == "ready", cv
    return cv


# ---------------------------------------------------------------- 02: Use this, Discard
def test_use_this_makes_the_uploaded_cv_and_its_draft_current_and_keeps_only_the_latest_cv(workspace, board):
    from give_me_jobs.config import load_settings
    from give_me_jobs.pipeline import App
    profile = workspace / "profile"
    word = word_cv()
    draft = ready(board, name="Marina CV.docx", data=word)["draft"]
    before = App(load_settings(workspace)).inputs

    response = board.change("/api/cv/use", {})

    assert response.status_code == 200, response.text
    assert (profile / "master_cv.docx").read_bytes() == word
    assert not (profile / "master_cv.pdf").exists()  # only the latest CV is kept
    settings = load_settings(workspace)
    assert settings.path("master_cv") == (profile / "master_cv.docx").resolve()
    assert settings.profile == draft  # the Fact bank is the draft the Candidate looked over
    assert files(profile / "import") == {}
    after = App(settings).inputs  # what the next Run compares each Job's scores against
    assert after["master_cv"] != before["master_cv"] and after["fact_bank"] != before["fact_bank"]
    cv = response.json()["cv"]
    assert cv["state"] == "none"
    assert cv["current"]["file"] == "master_cv.docx"
    assert cv["current"]["readability"]["items"]  # the readability check, shown next
    assert board.get("/api/cv").json()["cv"]["current"]["file"] == "master_cv.docx"


def test_use_this_never_writes_into_the_fictional_example_candidate(workspace, board):
    from give_me_jobs.config import load_settings
    (workspace / "config" / "settings.local.yaml").write_text(
        "paths:\n  master_profile: profile.example/master_profile.yaml\n  master_cv: profile.example/master_cv.pdf\n",
        encoding="utf-8")
    ready(board)

    assert board.change("/api/cv/use", {}).status_code == 200

    assert not (workspace / "profile.example").exists()
    settings = load_settings(workspace)
    assert settings.path("master_profile") == (workspace / "profile" / "master_profile.yaml").resolve()
    assert settings.path("master_cv") == (workspace / "profile" / "master_cv.pdf").resolve()
    assert settings.onboarding_needed is None


def test_a_cv_that_cant_be_put_in_place_changes_nothing_and_says_how_to_go_on(workspace, board):
    profile = workspace / "profile"
    fact_bank = (profile / "master_profile.yaml").read_bytes()
    ready(board, name="Marina CV.docx", data=word_cv())
    (profile / "master_cv.docx").mkdir()  # where the CV goes can't be written (like a file open in another program)

    response = board.change("/api/cv/use", {})

    assert response.status_code == 409, response.text
    assert "try Use this again" in response.json()["error"]
    assert (profile / "master_profile.yaml").read_bytes() == fact_bank
    assert (profile / "master_cv.pdf").exists()
    assert board.get("/api/cv").json()["cv"]["state"] == "ready"  # the draft waits, to be used once it can be


def test_use_this_puts_the_cv_in_the_profile_folder_and_never_touches_a_cv_kept_elsewhere(workspace, board):
    from give_me_jobs.config import load_settings
    elsewhere = workspace / "Documents" / "my cv.pdf"
    elsewhere.parent.mkdir()
    elsewhere.write_bytes(b"%PDF the Candidate's own copy")
    (workspace / "config" / "settings.local.yaml").write_text("paths:\n  master_cv: Documents/my cv.pdf\n",
                                                              encoding="utf-8")
    ready(board)

    assert board.change("/api/cv/use", {}).status_code == 200

    assert elsewhere.read_bytes() == b"%PDF the Candidate's own copy"  # outside profile/: never written or removed
    assert load_settings(workspace).path("master_cv") == (workspace / "profile" / "master_cv.pdf").resolve()
    assert (workspace / "profile" / "master_cv.pdf").read_bytes() == (EXAMPLE / "master_cv.pdf").read_bytes()


def test_when_any_step_of_use_this_fails_everything_is_as_it_was(workspace, board):
    profile = workspace / "profile"
    word = word_cv()
    ready(board, name="Marina CV.docx", data=word)
    (profile / "master_profile.yaml").unlink()
    (profile / "master_profile.yaml").mkdir()  # the Fact bank can't be written (like a disk error)
    before = {name: data for name, data in files(profile).items() if not name.startswith("import")}

    response = board.change("/api/cv/use", {})

    assert response.status_code == 409, response.text
    assert "Nothing was changed" in response.json()["error"]
    assert {name: data for name, data in files(profile).items() if not name.startswith("import")} == before
    assert not (profile / "master_cv.docx").exists()
    assert board.get("/api/cv").json()["cv"]["state"] == "ready"


def test_the_import_says_whether_a_fact_bank_is_in_use_so_the_page_asks_before_sending(workspace, board):
    assert board.get("/api/cv").json()["cv"]["fact_bank"] is True
    (workspace / "profile" / "master_profile.yaml").unlink()
    assert board.get("/api/cv").json()["cv"]["fact_bank"] is False


def test_discard_removes_the_upload_and_its_draft_and_changes_nothing_else(workspace, board):
    before = {name: data for name, data in files(workspace / "profile").items() if not name.startswith("import")}
    ready(board)

    response = board.change("/api/cv/discard", {})

    assert response.status_code == 200, response.text
    assert response.json()["cv"]["state"] == "none"
    assert files(workspace / "profile" / "import") == {}
    assert {name: data for name, data in files(workspace / "profile").items()} == before


@pytest.mark.parametrize("change", ["use", "discard"])
def test_use_this_and_discard_need_a_draft_ready(workspace, board, change):
    response = board.change(f"/api/cv/{change}", {})

    assert response.status_code == 409
    assert "Upload your CV" in response.json()["error"]


# ---------------------------------------------------------------- 03: the Application answers the CV states
FROM_THE_CV = {"identity.city", "identity.state", "identity.country", "identity.current_company",
               "identity.current_title", "identity.english_level", "identity.portuguese_level",
               "identity.spanish_level", "identity.linkedin_url"}


def read_with_place(**place) -> dict:
    """The AI's read of the example CV, with where the Candidate lives as the CV writes it."""
    return {**example_fact_bank(), "place": place}


def saved_answers(workspace) -> dict:
    return yaml.safe_load((workspace / "profile" / "application_answers.yaml").read_text(encoding="utf-8"))


def save_answers(board, answers: dict):
    """A change to the Application answers saved from the Preferences page, as the page sends it."""
    return board.change("/api/preferences", {"changes": {"answers": answers}})


def test_the_review_lists_each_application_answer_the_cv_would_change_and_only_those(workspace, board):
    from helpers import answering
    answering(workspace, "identity", city="Recife", current_title="Product Manager", english_level=None)
    board.server.ai = FakeAI(read_with_place(city="Curitiba", state="Paraná", country="Brazil"))
    upload(board)

    cv = read_to_the_end(board)

    changes = {c["key"]: (c["current"], c["new"]) for c in cv["answers"]}
    assert changes == {"identity.city": ("Recife", "Curitiba"),
                       "identity.current_title": ("Product Manager", "Senior Product Manager"),
                       "identity.english_level": (None, "Fluent")}  # the rest are the same, or not in the CV
    assert all(c["label"] for c in cv["answers"])
    assert {"what": "State or province", "text": "Paraná", "why": "not in your CV's text"} in cv["left_out"]


def test_the_answers_a_cv_states_are_never_sensitive_ones(workspace, board):
    from helpers import answering
    answering(workspace, "identity", **{k.split(".")[1]: None for k in FROM_THE_CV})
    board.server.ai = FakeAI({**read_with_place(city="Curitiba", country="Brazil"),
                              "work_eligibility": {"authorized_to_work_in_brazil": True}, "nationality": "Brazilian"})
    upload(board)

    cv = read_to_the_end(board)

    # every one the CV states; an empty LinkedIn answer stays empty, as forms already take the CV's
    assert {c["key"] for c in cv["answers"]} == FROM_THE_CV - {"identity.state", "identity.linkedin_url"}


def test_a_linkedin_address_the_candidate_typed_follows_the_new_cv(workspace, board):
    from helpers import answering
    answering(workspace, "identity", linkedin_url="https://www.linkedin.com/in/an-old-address")
    board.server.ai = FakeAI(read_with_place())
    upload(board)

    cv = read_to_the_end(board)

    assert [(c["current"], c["new"]) for c in cv["answers"] if c["key"] == "identity.linkedin_url"] == [
        ("https://www.linkedin.com/in/an-old-address", "https://www.linkedin.com/in/marina-ventura-example")]


def test_use_this_saves_the_answers_and_the_newest_wins_until_the_next_import(workspace, board):
    from helpers import answering
    answering(workspace, "identity", city="Recife")
    board.server.ai = FakeAI(read_with_place(city="Curitiba", country="Brazil"))
    upload(board)
    read_to_the_end(board)
    eligibility = saved_answers(workspace)["work_eligibility"]

    assert board.change("/api/cv/use", {}).status_code == 200
    assert saved_answers(workspace)["identity"]["city"] == "Curitiba"
    assert saved_answers(workspace)["work_eligibility"] == eligibility  # nothing else changes

    assert save_answers(board, {"identity.city": "Porto Alegre"}).status_code == 200  # the Candidate's newer answer
    assert saved_answers(workspace)["identity"]["city"] == "Porto Alegre"
    assert board.get("/api/cv").json()["cv"]["state"] == "none"  # nothing reads the CV again on its own

    upload(board)  # a new import: its CV is newest now
    assert [(c["current"], c["new"]) for c in read_to_the_end(board)["answers"] if c["key"] == "identity.city"] == [
        ("Porto Alegre", "Curitiba")]
    assert board.change("/api/cv/use", {}).status_code == 200
    assert saved_answers(workspace)["identity"]["city"] == "Curitiba"


# ---------------------------------------------------------------- 04: uploading again asks first
@pytest.mark.parametrize("has", ["a CV and a Fact bank", "a Fact bank only", "a CV only"])
def test_uploading_again_asks_first_and_keeps_nothing_until_the_candidate_says_replace(workspace, board, has):
    profile = workspace / "profile"
    if has == "a Fact bank only":
        (profile / "master_cv.pdf").unlink()
    if has == "a CV only":
        (profile / "master_profile.yaml").unlink()
    board.server.ai = FakeAI(example_fact_bank())

    for refused in (upload(board, replace=None), upload(board, replace=False)):
        assert refused.status_code == 409, refused.text
        assert "overwritten" in refused.json()["confirm"]
    assert board.get("/api/cv").json()["cv"]["state"] == "none"
    assert board.server.ai.sent == []

    assert upload(board, replace=True).status_code == 202
    assert read_to_the_end(board)["state"] == "ready"


def test_a_first_cv_is_uploaded_without_asking(workspace, board):
    (workspace / "profile" / "master_cv.pdf").unlink()
    (workspace / "profile" / "master_profile.yaml").unlink()
    board.server.ai = FakeAI(example_fact_bank())

    assert upload(board, replace=None).status_code == 202


def test_a_read_the_board_was_closed_during_is_failed_with_how_to_go_on(workspace, board):
    folder = workspace / "profile" / "import"
    folder.mkdir()
    (folder / "upload.pdf").write_bytes((EXAMPLE / "master_cv.pdf").read_bytes())
    (folder / "import.json").write_text(json.dumps({"state": "reading", "name": "cv.pdf"}), encoding="utf-8")

    cv = board.get("/api/cv").json()["cv"]

    assert cv["state"] == "failed"
    assert "Upload it again" in cv["error"]
