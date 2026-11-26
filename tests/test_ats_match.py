"""The ATS match: requirement coverage estimated against the Fact bank, stored with each Job, never the employer's
score. The AI is faked with fixed requirement and rating payloads."""
import re

import pytest

from give_me_jobs import reports
from give_me_jobs.ats_match import ats_of
from give_me_jobs.config import load_settings
from give_me_jobs.pipeline import App
from helpers import (ACME_RATINGS, ACME_REQUIREMENTS, FakeAI, ats_ai, estimate, gmj_in_process, job_of, met, ratings,
                     report_entry)

def test_the_percent_weighs_must_haves_double_gives_half_for_partly_met_and_unknowns_give_the_up_to(app, sample_jobs):
    app.ingest(sample_jobs)

    ats = estimate(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    # earned: 3 Must-haves × 2 + half of 2 + 1 Nice-to-have = 8 of 11 points; the unknown Nice-to-have would add 1
    assert (ats["percent"], ats["up_to"], ats["points"], ats["out_of"]) == (73, 82, 8, 11)
    assert (ats["tier"], ats["method"], ats["label"]) == ("C", "ai", "Estimate (±10)")
    assert [(r["kind"], r["skill"], r["rating"], r["evidence"]) for r in ats["requirements"]] == [
        ("must_have", "B2B", "met", ["arp_spm_4", "arp_pm_1"]), ("must_have", "AI Agents", "met", ["arp_spm_1"]),
        ("must_have", "Event-driven Architecture", "met", ["arp_spm_5"]),
        ("must_have", "Cloud", "partly_met", ["arp_pm_1"]), ("nice_to_have", "Payments", "met", ["arp_spm_4"]),
        ("nice_to_have", "Startup", "not_met", []), ("nice_to_have", "Portuguese", "unknown", [])]
    assert ats["requirements"][0]["quote"] == "5+ years of product management experience in B2B SaaS or fintech"


@pytest.mark.parametrize("rated, expected", [
    (met(4, 2), "A"),                      # every Must-have, more than half the Nice-to-haves
    (met(4, 1), "B"),                      # every Must-have, but not more than half the Nice-to-haves
    (met(4, 0), "B"),
    (met(3, 3, partly="partly_met"), "C"),  # a partly met Must-have isn't met; 3 of 4 is more than half
    (met(2, 3), "D"),                      # exactly half the Must-haves is not more than half
    (met(0, 0, partly="unknown"), "D"),
])
def test_the_tier_follows_how_many_must_haves_and_nice_to_haves_are_met(app, sample_jobs, rated, expected):
    app.ingest(sample_jobs)

    assert estimate(app, "Acme AI", ACME_REQUIREMENTS, rated)["tier"] == expected


@pytest.mark.parametrize("rated, expected", [(met(4, 0), "A"), (met(3, 0), "C")])
def test_with_no_nice_to_haves_every_must_have_met_is_tier_a(app, sample_jobs, rated, expected):
    app.ingest(sample_jobs)

    assert estimate(app, "Acme AI", ACME_REQUIREMENTS[:4], rated)["tier"] == expected  # the four Must-haves only


def test_a_rating_may_cite_a_language_education_entry_or_certification_the_cv_holds(app, sample_jobs):
    app.ingest(sample_jobs)
    portuguese = met(4, 2)[:-1]  # every requirement met but Portuguese, rated here

    by_language = estimate(app, "Acme AI", ACME_REQUIREMENTS,
                           portuguese + ratings(("Portuguese", "met", "language:Portuguese")))
    by_nothing_held = estimate(app, "Acme AI", ACME_REQUIREMENTS,
                               portuguese + ratings(("Portuguese", "met", "language:German")))

    assert next(r for r in by_language["requirements"] if r["skill"] == "Portuguese")["evidence"] == [
        "language:Portuguese"]
    assert (by_language["percent"], by_language["tier"]) == (100, "A")
    assert next(r for r in by_nothing_held["requirements"] if r["skill"] == "Portuguese")["rating"] == "unknown"


def test_synonyms_count_as_one_requirement_and_repeating_a_keyword_earns_nothing_more(app, sample_jobs):
    app.ingest(sample_jobs)
    requirements = [  # the posting names APIs three times, in three wordings
        {"kind": "must_have", "skill": "REST APIs", "quote": "Strong technical background: APIs"},
        {"kind": "nice_to_have", "skill": "developer platform",
         "quote": "Work closely with our API and integrations team on our developer platform."},
        {"kind": "must_have", "skill": "api", "quote": "Strong technical background: APIs"},
        {"kind": "nice_to_have", "skill": "Startup", "quote": "Startup experience (Series B)."},
    ]

    ats = estimate(app, "Acme AI", requirements, ratings(("APIs", "met", "arp_pm_1"), ("Startup", "not_met")))

    assert [(r["kind"], r["skill"]) for r in ats["requirements"]] == [("must_have", "APIs"), ("nice_to_have", "Startup")]
    assert (ats["percent"], ats["points"], ats["out_of"]) == (67, 2, 3)  # one Must-have met of 2 + 1 points


def test_credit_needs_evidence_from_the_fact_bank_or_the_rating_becomes_unknown(app, sample_jobs):
    app.ingest(sample_jobs)
    rated = ratings(("B2B", "met", "arp_spm_4"),
                       ("AI Agents", "met", "arp_spm_1", "acme_99"),  # acme_99 is no bullet of the Fact bank
                       ("Event-driven Architecture", "partly_met", "kafka_expert"),
                       ("Cloud", "met"),                              # credit claimed with no evidence at all
                       ("Payments", "met", "arp_spm_4"), ("Startup", "not_met"), ("Portuguese", "not_met"))

    ats = estimate(app, "Acme AI", ACME_REQUIREMENTS, rated)

    assert [(r["skill"], r["rating"]) for r in ats["requirements"]] == [
        ("B2B", "met"), ("AI Agents", "unknown"), ("Event-driven Architecture", "unknown"), ("Cloud", "unknown"),
        ("Payments", "met"), ("Startup", "not_met"), ("Portuguese", "not_met")]
    assert (ats["percent"], ats["up_to"]) == (27, 82)  # 3 of 11 points; up to 9 if the three unknowns are met


def test_a_requirement_whose_quote_is_not_in_the_posting_is_dropped(app, sample_jobs):
    app.ingest(sample_jobs)
    requirements = ACME_REQUIREMENTS[:2] + [
        {"kind": "must_have", "skill": "Kubernetes", "quote": "Deep Kubernetes expertise"},  # not in the posting
        {"kind": "must_have", "skill": "SQL", "quote": ""},
    ]

    ats = estimate(app, "Acme AI", requirements, ACME_RATINGS + ratings(("Kubernetes", "not_met"), ("SQL", "met")))

    assert [r["skill"] for r in ats["requirements"]] == ["B2B", "AI Agents"]
    assert (ats["percent"], ats["tier"]) == (100, "A")  # every Must-have met, and no Nice-to-have asked for


def test_the_requirement_analysis_is_reused_until_the_posting_text_changes(app, sample_jobs):
    app.ingest(sample_jobs)
    first = estimate(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)
    other_reading = ACME_REQUIREMENTS[:2]  # what the AI would answer now, if it were asked again

    again = estimate(app, "Acme AI", other_reading, met(4, 3))  # same posting: only the ratings are new

    assert [r["skill"] for r in again["requirements"]] == [r["skill"] for r in first["requirements"]]
    assert (again["percent"], again["tier"]) == (100, "A")

    acme = job_of(app, "Acme AI")
    app.tracker.update_job(acme["uid"], description=acme["description"] + "\n- Experience with Kafka.")
    changed = estimate(app, "Acme AI", other_reading, met(4, 3))

    assert [r["skill"] for r in changed["requirements"]] == ["B2B", "AI Agents"]


def test_a_posting_the_ai_finds_no_requirements_in_is_not_read_again_until_it_changes(app, sample_jobs):
    app.ingest(sample_jobs)
    uid = job_of(app, "Acme AI")["uid"]
    app.llm = ai = ats_ai([], [])  # nothing it can quote

    app.evaluate([uid], force=True)
    app.evaluate([uid], force=True)

    assert ai.asked["extract"] == 1
    ats = ats_of(app.tracker.job(uid))
    assert ats["method"] == "rough" and "The AI found no requirements it could quote from the posting." in ats["caveats"]


def test_without_an_ai_the_match_is_a_rough_keyword_coverage_estimate_with_no_tier(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()

    ats = ats_of(job_of(app, "Acme AI"))

    # 11 taxonomy terms in the requirements (2 points each), 7 of them named by the master CV; all 17 others (1 point
    # each)
    assert (ats["percent"], ats["up_to"], ats["points"], ats["out_of"]) == (79, 79, 31, 39)
    assert (ats["tier"], ats["method"], ats["label"]) == (None, "rough", "Rough estimate (no AI)")
    assert [r["skill"] for r in ats["requirements"] if r["rating"] != "met"] == [
        "AI Product Management", "Generative AI", "Technical Product Management", "SaaS"]
    # the Fact bank proves technical product management (a verified equivalent) though the master CV never says it;
    # SaaS's verified list in the Fact bank is empty
    assert [r["skill"] for r in ats["requirements"] if r["surface"]] == ["Technical Product Management"]
    eda = next(r for r in ats["requirements"] if r["skill"] == "Event-driven Architecture")
    assert (eda["kind"], eda["evidence"]) == ("must_have", ["arp_spm_5"])
    assert not {"English", "Startup"} & {r["skill"] for r in ats["requirements"]}  # languages, company signals


def _matched(app) -> set[str]:
    return {r["company"] for r in app.tracker.jobs() if ats_of(r)}


def test_only_jobs_past_eligibility_and_the_pre_filter_get_an_ats_match(workspace, sample_jobs):
    (workspace / "config" / "settings.local.yaml").write_text("scoring:\n  heuristic_prefilter: 65\n", encoding="utf-8")
    app = App(load_settings(workspace))
    app.ingest(sample_jobs)
    app.evaluate()

    ineligible = {r["company"] for r in app.tracker.jobs() if r["eligibility"] == "INELIGIBLE"}
    assert {"Gringo Corp", "DevTools Inc"} <= ineligible
    # DataGmbH is eligible, but its rules-based score of 59 is under the pre-filter of 65
    assert _matched(app) == {"Acme AI", "Trappy", "PayLatam", "BuildFast", "TimeZoneCo"}


INTERNAL_CODES = ["must_have", "nice_to_have", "partly_met", "not_met", "rough", "posting_hash", "ELIGIBLE", "stage:"]


def _internal_codes(text: str) -> list[str]:
    return [code for code in INTERNAL_CODES if re.search(rf"\b{code}\b", text)]


def _ats_section(shown: str) -> list[str]:
    lines = shown.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("ATS match:"))
    end = next((i for i in range(start + 1, len(lines)) if lines[i] and not lines[i].startswith(" ")), len(lines))
    return lines[start:end]


def test_show_presents_the_ats_match_as_an_estimate_with_each_requirement_and_its_evidence(app, sample_jobs):
    app.ingest(sample_jobs)
    estimate(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    shown = gmj_in_process("show", job_of(app, "Acme AI")["uid"][:8])

    assert shown.exit_code == 0, shown.output
    ats = _ats_section(shown.output)
    bullet = {b.id: b.text for b in app.profile.bullets}
    assert ats[0] == "ATS match: 73%, up to 82% if the unknowns are met · Tier C · Estimate (±10)"
    assert ats[1:9] == [
        "  Must-haves (3 of 4 met):",
        '    + B2B: met — "5+ years of product management experience in B2B SaaS or fintech"',
        f'        Your CV: "{bullet["arp_spm_4"]}"',
        f'        Your CV: "{bullet["arp_pm_1"]}"',
        '    + AI Agents: met — "Hands-on experience shipping LLM, AI agents or generative AI features"',
        f'        Your CV: "{bullet["arp_spm_1"]}"',
        '    + Event-driven Architecture: met — "event-driven architecture"',
        f'        Your CV: "{bullet["arp_spm_5"]}"']
    text = "\n".join(ats)
    assert f'    ~ Cloud: partly met — "cloud (AWS)"\n        Your CV: "{bullet["arp_pm_1"]}"' in text
    assert "  Nice-to-haves (1 of 3 met):" in text
    assert '    - Startup: not met — "Startup experience (Series B)."' in text
    assert '    ? Portuguese: unknown — "Portuguese or Spanish is a plus"' in text
    assert "8 of 11 points" in text
    assert "not the employer's score" in text and "doesn't mean rejection" in text
    assert not _internal_codes(shown.output)
    assert not re.search(r"\barp_\w+", shown.output)  # no Fact bank bullet id, only its words


def test_show_labels_the_no_ai_match_a_rough_estimate_without_a_tier(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()

    shown = gmj_in_process("show", job_of(app, "Acme AI")["uid"][:8])

    assert shown.exit_code == 0, shown.output
    ats = "\n".join(_ats_section(shown.output))
    assert ats.startswith("ATS match: 79% · Rough estimate (no AI)\n")
    assert "  From the posting's requirements, could be surfaced by tailoring (your Fact bank proves it, your CV " \
           "doesn't name it): Technical Product Management" in ats
    assert "  From the posting's requirements, not in your CV or your Fact bank: AI Product Management, Generative AI, " \
           "SaaS" in ats
    assert "Tier" not in ats and "Estimate (±10)" not in ats
    assert not _internal_codes(shown.output)


def test_the_daily_report_gives_each_best_job_its_ats_match_with_its_label(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()  # no AI: rough estimates
    estimate(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    report = reports.daily(app).read_text(encoding="utf-8")

    assert "    - ATS match: 73%, up to 82% if the unknowns are met · Tier C · Estimate (±10)" in \
           report_entry(report, "Acme AI")
    paylatam = [line for line in report_entry(report, "PayLatam") if line.startswith("    - ATS match: ")]
    assert len(paylatam) == 1 and paylatam[0].endswith("% · Rough estimate (no AI)")


class BrokenAI(FakeAI):
    def complete_json(self, system, user, **kw):
        raise RuntimeError("the AI answered with something that isn't JSON")


def test_when_the_ai_cannot_read_the_requirements_the_rough_estimate_is_shown_and_says_why(app, sample_jobs):
    app.ingest(sample_jobs)
    uid = job_of(app, "Acme AI")["uid"]
    app.llm = BrokenAI()
    app.evaluate([uid], force=True)

    ats = ats_of(app.tracker.job(uid))

    assert (ats["percent"], ats["tier"], ats["label"]) == (79, None, "Rough estimate (no AI)")
    assert any("couldn't read the posting's requirements" in c for c in ats["caveats"])
