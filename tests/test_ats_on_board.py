"""The ATS match on the board: cards show it as an estimate, in the employer's system's own words when that system is
known, with before → after tailoring; the card detail shows its full breakdown. Nothing is shown until it has been
calculated. Seam 2: the board's JSON interface, in-process, against a throwaway workspace with the fictional example
candidate. The AI is faked."""
import re
from dataclasses import replace

from helpers import ACME_RATINGS, ACME_REQUIREMENTS, evaluated, job_of, ratings


def _tracked(app, sample_jobs, company: str = "Acme AI") -> str:
    """This company's sample Job found and evaluated (no AI: a rough estimate); its uid."""
    app.ingest([j for j in sample_jobs if j.company == company])
    app.evaluate()
    return job_of(app, company)["uid"]


def test_a_card_on_a_known_system_says_how_that_system_would_likely_show_the_match(app, sample_jobs, board):
    _tracked(app, sample_jobs)  # Acme AI's posting is on Greenhouse
    evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)  # 73%, Tier C

    ats = board.card("Acme AI")[1]["ats"]

    assert (ats["percent"], ats["label"]) == (73, "Estimate (±10)")
    assert ats["native"] == "On Greenhouse this would likely show as Partial"


def test_a_rough_estimate_is_never_put_in_the_systems_own_words(app, sample_jobs, board):
    _tracked(app, sample_jobs)  # on Greenhouse, but no AI

    ats = board.card("Acme AI")[1]["ats"]

    assert ats == {"percent": 79, "label": "Rough estimate (no AI)"}


TAILORED_RATINGS = ratings(  # how the AI reads the Tailored CV: Cloud is now plainly met (82%, Tier B)
    ("B2B", "met", "arp_spm_4", "arp_pm_1"), ("AI Agents", "met", "arp_spm_1"),
    ("Event-driven Architecture", "met", "arp_spm_5"), ("Cloud", "met", "arp_pm_1"),
    ("Payments", "met", "arp_spm_4"), ("Startup", "not_met"), ("Portuguese", "unknown"))


def _tailored(app, sample_jobs) -> str:
    """Acme AI evaluated at 73% (Tier C), then lightly optimised into a Tailored CV the AI reads at 82% (Tier B); its
    uid."""
    _tracked(app, sample_jobs)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)
    app.llm.payload["ratings"] = TAILORED_RATINGS
    app.prepare(uid, check_live=False)
    return uid


def test_a_tailored_card_shows_the_match_before_and_after_tailoring(app, sample_jobs, board):
    _tailored(app, sample_jobs)

    ats = board.card("Acme AI")[1]["ats"]

    assert (ats["percent"], ats["tailoring"]) == (73, "73% → 82% with the Tailored CV")


def test_a_card_whose_cv_wasnt_tailored_shows_no_before_and_after(app, sample_jobs, board):
    _tracked(app, sample_jobs)
    evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    assert "tailoring" not in board.card("Acme AI")[1]["ats"]


def _detail(board, company: str = "Acme AI") -> dict:
    """What opening this company's card shows."""
    response = board.get(f"/api/cards/{board.card(company)[1]['key']}")
    assert response.status_code == 200, response.text
    return response.json()


def test_the_detail_gives_the_match_with_its_up_to_range_its_tier_and_the_systems_own_words(app, sample_jobs, board):
    _tracked(app, sample_jobs)
    evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    ats = _detail(board)["ats"]

    assert (ats["percent"], ats["label"]) == (73, "Estimate (±10)")
    assert ats["up_to"] == "Up to 82% if the unknowns are met"
    assert ats["tier"] == "Tier C: more than half the Must-haves met"
    assert ats["native"] == "On Greenhouse this would likely show as Partial"


def test_the_detail_of_a_rough_estimate_has_no_tier_and_no_systems_words(app, sample_jobs, board):
    _tracked(app, sample_jobs)

    ats = _detail(board)["ats"]

    assert (ats["percent"], ats["label"]) == (79, "Rough estimate (no AI)")
    assert not {"up_to", "tier", "native"} & set(ats)


PIX = "Launched instant payouts over Pix for 2,500 merchants, processing R$ 4.2 billion in the first year."
REST = "Shipped a REST API and webhooks for payment status, cutting merchant integration time from 6 weeks to 9 days."


def test_the_detail_lists_each_requirement_with_the_postings_words_its_rating_and_the_cv_evidence(app, sample_jobs,
                                                                                                   board):
    _tracked(app, sample_jobs)
    evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    must, nice = _detail(board)["ats"]["requirements"]

    assert (must["name"], must["met"]) == ("Must-haves", "3 of 4 met")
    assert must["items"][0] == {
        "skill": "B2B", "rating": "met", "tone": "good",
        "quote": "5+ years of product management experience in B2B SaaS or fintech",
        "evidence": [{"from": "Your CV", "text": PIX}, {"from": "Your CV", "text": REST}]}
    cloud = must["items"][3]
    assert (cloud["skill"], cloud["rating"], cloud["tone"], cloud["evidence"]) == (
        "Cloud", "partly met", "partial", [{"from": "Your CV", "text": REST}])
    assert (nice["name"], nice["met"]) == ("Nice-to-haves", "1 of 3 met")
    assert [(i["skill"], i["rating"], i["tone"], i["evidence"]) for i in nice["items"][1:]] == [
        ("Startup", "not met", "bad", []), ("Portuguese", "unknown", "unknown", [])]


KAFKA = ("Defined event-driven settlement contracts on Kafka with the core banking team, reducing reconciliation "
         "breaks by 60%.")
PAYOUTS_API = ("Led the payouts API platform from pilot to general availability, growing the team from 4 to 11 people "
               "across engineering, design and data.")


def test_the_detail_of_a_rough_estimate_lists_the_postings_keywords_and_what_tailoring_could_surface(app, sample_jobs,
                                                                                                     board):
    _tracked(app, sample_jobs)  # no AI; the master CV never says "technical product management"

    required = _detail(board)["ats"]["requirements"][0]

    assert required["name"] == "Keywords from the posting's requirements"
    assert required["met"].endswith(" in your CV")
    tpm = next(i for i in required["items"] if i["skill"] == "Technical Product Management")
    assert tpm == {"skill": "Technical Product Management", "rating": "not in your CV", "tone": "bad",
                   "note": "Could be surfaced by tailoring: your Fact bank proves it, your CV doesn't name it",
                   "evidence": [{"from": "Your Fact bank", "text": REST}, {"from": "Your Fact bank", "text": KAFKA},
                                {"from": "Your Fact bank", "text": PAYOUTS_API}]}


def test_the_detail_shows_the_three_checks_apart_from_the_percent_in_plain_words(app, sample_jobs, board):
    _tracked(app, sample_jobs)
    evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    checks = _detail(board)["ats"]["checks"]

    knockout = checks["knockout"]
    assert (knockout["name"], knockout["status"], knockout["tone"], knockout["summary"]) == (
        "Knockout check", "Not resolved yet", "unknown", "1 knockout requirement(s) to resolve")
    assert [(i["label"], i["status"], i["tone"]) for i in knockout["items"]] == [
        ("Where you live", "passed", "good"), ("Language", "passed", "good"),
        ("Minimum years", "not resolved yet", "unknown")]
    language, years = knockout["items"][1:]
    assert (language["quote"], language["answer"]) == ("Excellent English", "Fluent")
    assert years == {"label": "Minimum years", "status": "not resolved yet", "tone": "unknown",
                     "quote": "5+ years of product management experience in B2B SaaS or fintech.",
                     "detail": "The posting asks for 5+ years; you haven't answered it yet: answer your years of "
                               "experience in product in your Application answers to resolve it."}
    assert checks["title"] == {
        "name": "Title & seniority", "status": "In line with your level", "tone": "good",
        "detail": 'The posting is senior level ("Senior Product Manager, AI Platform"), like your most recent title '
                  '"Senior Product Manager". It asks for 5+ years; you have 8 in product.'}
    readability = checks["readability"]
    assert (readability["name"], readability["status"], readability["tone"], readability["limits"]) == (
        "CV readability", "Low risk of not being scored", "good",
        "Greenhouse: DOC, DOCX, PDF, RTF or TXT up to 2.5 MB")
    assert {"label": "Accepted format", "status": "passed", "tone": "good",
            "detail": "PDF (accepted: DOC, DOCX, PDF, RTF, TXT)"} in readability["items"]
    assert len(readability["items"]) == 13


def test_the_detail_shows_the_employers_system_with_its_tips_and_how_far_its_model_is_verified(app, sample_jobs, board):
    _tracked(app, sample_jobs)
    evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    system = _detail(board)["ats"]["system"]

    assert system["headline"] == "Greenhouse (Talent Matching) — on Greenhouse this would likely show as Partial."
    assert system["scoring"].startswith("Only if the employer turns it on: Talent Matching is part of the Real Talent "
                                        "add-on")
    assert system["reads"] == ("What it reads: your CV only, compared with the skills the recruiter calibrated (plus "
                               "optional years, titles and industry); related terms map to one skill; your form "
                               "answers don't count towards it.")
    assert "Keep the file under 2.5 MB; Greenhouse can't parse larger CVs." in system["tips"]
    assert system["verification"] == [
        "Verified from Greenhouse's own documentation (source: docs/research/ats-candidate-matching.md § Greenhouse).",
        "The label is gmj's reading of this estimate in Greenhouse's terms, not Greenhouse's own score."]
    assert "note" not in system


def test_the_detail_says_when_the_employers_system_ranks_against_other_applicants(app, sample_jobs, board):
    company = _elsewhere(app, sample_jobs, "icims")

    system = _detail(board, company)["ats"]["system"]

    assert system["headline"] == "iCIMS (Candidate Ranking using Role Fit) — general rules apply."
    assert "ranks you against the other applicants for the same job" in system["note"]
    assert "Unverified about iCIMS: the tier mechanics and the add-on status (snippet only); its audit figures and " \
           "knockout questions; its CV parsing and file limits (docs behind a login)." in system["verification"]


def test_the_detail_shows_the_match_before_and_after_tailoring_and_the_decision_in_plain_words(app, sample_jobs,
                                                                                                board):
    _tailored(app, sample_jobs)

    tailoring = _detail(board)["ats"]["tailoring"]

    assert tailoring == {
        "before_after": "73% → 82% with the Tailored CV · Tier C → B",
        "changed": ["Cloud: partly met → met"],
        "decision": "Light optimisation",
        "reasons": ["ATS match 73% is under 80%: your most relevant bullets and skills go first.",
                    "Not in your Fact bank, so never added: SaaS, Generative AI, AI Product Management."]}


def test_the_detail_says_how_the_match_is_calculated_and_what_it_is_not(app, sample_jobs, board):
    _tracked(app, sample_jobs)
    evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    ats = _detail(board)["ats"]

    assert ats["how"] == ("Each Must-have counts 2 points and each Nice-to-have 1; partly met earns half, and an "
                          "unknown earns nothing until your CV shows it; 8 of 11 points.")
    assert "An estimate (±10), not the employer's score: each employer sets up its system its own way, and many " \
           "don't score candidates at all." in ats["caveats"]


def test_a_job_without_a_calculated_match_shows_no_ats_number_anywhere(app, sample_jobs, board):
    uid = _tracked(app, sample_jobs)
    app.tracker.update_job(uid, ats_explanation=None)  # scored before ATS matches were worked out
    _tracked(app, sample_jobs, "Gringo Corp")  # filtered out before any ATS match

    for company in ("Acme AI", "Gringo Corp"):
        response = board.get(f"/api/cards/{board.card(company)[1]['key']}")
        assert "ats" not in response.json()
        assert "ATS" not in response.text and "Estimate" not in response.text and "Tier" not in response.text
    assert "ATS" not in board.get("/api/board").text and "Estimate" not in board.get("/api/board").text


CODES = re.compile(  # internal codes: snake_case (rating and status codes, answer keys, bullet ids, file names),
    r"\b[a-z]+_[a-z_]+\b|\b(?:READY|LIGHT_OPTIMIZATION|CUSTOM_CV|MANUAL_REVIEW)\b"  # decision codes, and files
    r"|\.yaml\b|\.docx\b|\.pdf\b", re.IGNORECASE)


def _texts(node) -> list[str]:
    """Every text a response holds (its values: the keys are the page's handles, never shown)."""
    if isinstance(node, dict):
        return [t for v in node.values() for t in _texts(v)]
    if isinstance(node, list):
        return [t for v in node for t in _texts(v)]
    return [str(node)]


def test_the_breakdown_carries_no_internal_ids_codes_or_file_names(app, sample_jobs, board):
    _tailored(app, sample_jobs)  # AI estimate, tailored, on Greenhouse: every part of the breakdown is there
    company = _elsewhere(app, sample_jobs, "icims")

    shown = [_detail(board)["ats"], _detail(board, company)["ats"], board.card("Acme AI")[1]["ats"]]

    assert [t for t in _texts(shown) if CODES.search(t)] == []
    ids = [r["uid"][:8] for r in app.tracker.jobs()] + ["arp_"]  # Job ids and the example Fact bank's bullet ids
    assert [i for i in ids if any(i in t for t in _texts(shown))] == []


def _elsewhere(app, sample_jobs, system: str | None) -> str:
    """Acme AI's posting, tracked as another employer's on `system` and evaluated with the fake AI (73%, Tier C); the
    company's name."""
    acme = next(j for j in sample_jobs if j.company == "Acme AI")
    company = f"Acme on {system or 'an unknown system'}"
    app.ingest([replace(acme, external_id=f"acme-{system}", company=company, ats=system)])
    evaluated(app, company, ACME_REQUIREMENTS, ACME_RATINGS)
    return company


def test_a_card_on_an_unknown_system_has_no_native_label(app, sample_jobs, board):
    company = _elsewhere(app, sample_jobs, None)

    ats = board.card(company)[1]["ats"]

    assert ats == {"percent": 73, "label": "Estimate (±10)"}


def test_a_card_on_a_system_that_ranks_against_other_applicants_has_no_native_label(app, sample_jobs, board):
    company = _elsewhere(app, sample_jobs, "icims")

    assert board.card(company)[1]["ats"] == {"percent": 73, "label": "Estimate (±10)"}


def test_a_card_on_a_percent_scoring_system_says_it_in_that_systems_words(app, sample_jobs, board):
    company = _elsewhere(app, sample_jobs, "lever")

    assert board.card(company)[1]["ats"]["native"] == "On Lever this would likely show as a Talent Fit of about 73%"


def test_the_page_shows_the_ats_match_breakdown_in_the_glossarys_words(board):
    page = board.get("/").text

    for words in ("ATS match breakdown", "Before → after tailoring", "Separate checks (never averaged into the percent)",
                  "Employer's system", "How it's calculated", "Keep in mind"):
        assert words in page, words


def test_a_latest_search_row_shows_the_match_as_its_card_does(app, sample_jobs, board, tmp_path):
    from give_me_jobs import runs
    from helpers import jobs_file
    runs.daily(app, from_file=jobs_file(tmp_path, 0))  # a Run finds Acme AI (sample job 0)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)  # then the AI reads it: 73%, Tier C
    app.llm.payload["ratings"] = TAILORED_RATINGS
    app.prepare(uid, check_live=False)  # and its Tailored CV reads at 82%

    row = next(r for r in board.get("/api/search").json()["jobs"] if r["company"] == "Acme AI")

    assert row["ats"] == board.card("Acme AI")[1]["ats"] == {
        "percent": 73, "label": "Estimate (±10)", "native": "On Greenhouse this would likely show as Partial",
        "tailoring": "73% → 82% with the Tailored CV"}
