"""The ATS match: requirement coverage estimated against the Fact bank, stored with each Job, never the employer's
score. The AI is faked with fixed requirement and rating payloads."""
import re

import pytest

from give_me_jobs import reports
from give_me_jobs.ats_match import ats_of
from give_me_jobs.config import load_settings
from give_me_jobs.pipeline import App
from helpers import gmj_in_process

FIT = {  # the AI's Fit score payload: not what these tests look at
    "scores": {"pm_responsibilities": 22, "experience_seniority": 18, "technical_domain": 16, "ai_data_software": 12,
               "company_strategy": 8, "language_collaboration": 9},
    "top_reasons": [], "risks": [], "unmet_mandatory": [], "remote_eligibility": "unclear", "eligibility_quote": "",
}

ACME_REQUIREMENTS = [  # Acme AI's posting: four Must-haves and three Nice-to-haves, quoted verbatim
    {"kind": "must_have", "skill": "B2B", "quote": "5+ years of product management experience in B2B SaaS or fintech"},
    {"kind": "must_have", "skill": "AI Agents",
     "quote": "Hands-on experience shipping LLM, AI agents or generative AI features"},
    {"kind": "must_have", "skill": "Event-driven Architecture", "quote": "event-driven architecture"},
    {"kind": "must_have", "skill": "Cloud", "quote": "cloud (AWS)"},
    {"kind": "nice_to_have", "skill": "Payments", "quote": "Experience with capital markets or payments."},
    {"kind": "nice_to_have", "skill": "Startup", "quote": "Startup experience (Series B)."},
    {"kind": "nice_to_have", "skill": "Portuguese", "quote": "Portuguese or Spanish is a plus"},
]


def _ratings(*rows):
    return [{"skill": skill, "rating": rating, "bullet_ids": list(ids)} for skill, rating, *ids in rows]


ACME_RATINGS = _ratings(  # 3 Must-haves met and 1 partly met; 1 Nice-to-have met, 1 not met, 1 unknown
    ("B2B", "met", "arp_spm_4", "arp_pm_1"), ("AI Agents", "met", "arp_spm_1"),
    ("Event-driven Architecture", "met", "arp_spm_5"), ("Cloud", "partly_met", "arp_pm_1"),
    ("Payments", "met", "arp_spm_4"), ("Startup", "not_met"), ("Portuguese", "unknown"))


class FakeAI:
    """An available AI answering every request with the same payload: the Fit scores, the posting's requirements
    and their ratings."""
    unavailable_reason = None
    available = True

    def __init__(self, requirements, ratings):
        self.payload = {**FIT, "requirements": requirements, "ratings": ratings}

    def complete_json(self, system, user, **kw):
        return self.payload


def _job(app, company):
    return next(r for r in app.tracker.jobs(where="company=?", params=(company,)))


def _estimate(app, company, requirements, ratings):
    """Evaluate one Job with the fake AI and return its stored ATS match."""
    uid = _job(app, company)["uid"]
    app.llm = FakeAI(requirements, ratings)
    app.evaluate([uid], force=True)
    return ats_of(app.tracker.job(uid))


def test_the_percent_weighs_must_haves_double_gives_half_for_partly_met_and_unknowns_give_the_up_to(app, sample_jobs):
    app.ingest(sample_jobs)

    ats = _estimate(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    # earned: 3 Must-haves × 2 + half of 2 + 1 Nice-to-have = 8 of 11 points; the unknown Nice-to-have would add 1
    assert (ats["percent"], ats["up_to"], ats["points"], ats["out_of"]) == (73, 82, 8, 11)
    assert (ats["tier"], ats["method"], ats["label"]) == ("C", "ai", "Estimate (±10)")
    assert [(r["kind"], r["skill"], r["rating"], r["evidence"]) for r in ats["requirements"]] == [
        ("must_have", "B2B", "met", ["arp_spm_4", "arp_pm_1"]), ("must_have", "AI Agents", "met", ["arp_spm_1"]),
        ("must_have", "Event-driven Architecture", "met", ["arp_spm_5"]),
        ("must_have", "Cloud", "partly_met", ["arp_pm_1"]), ("nice_to_have", "Payments", "met", ["arp_spm_4"]),
        ("nice_to_have", "Startup", "not_met", []), ("nice_to_have", "Portuguese", "unknown", [])]
    assert ats["requirements"][0]["quote"] == "5+ years of product management experience in B2B SaaS or fintech"


MUSTS = ["B2B", "AI Agents", "Event-driven Architecture", "Cloud"]
NICES = ["Payments", "Startup", "Portuguese"]


def _met(musts: int, nices: int, partly: str = "not_met"):
    """Ratings meeting the first `musts` Must-haves and `nices` Nice-to-haves; the rest rated `partly`."""
    rows = [(s, "met" if i < musts else partly, "arp_spm_3") for i, s in enumerate(MUSTS)]
    rows += [(s, "met" if i < nices else partly, "arp_spm_3") for i, s in enumerate(NICES)]
    return _ratings(*rows)


@pytest.mark.parametrize("ratings, expected", [
    (_met(4, 2), "A"),                      # every Must-have, more than half the Nice-to-haves
    (_met(4, 1), "B"),                      # every Must-have, but not more than half the Nice-to-haves
    (_met(4, 0), "B"),
    (_met(3, 3, partly="partly_met"), "C"),  # a partly met Must-have isn't met; 3 of 4 is more than half
    (_met(2, 3), "D"),                      # exactly half the Must-haves is not more than half
    (_met(0, 0, partly="unknown"), "D"),
])
def test_the_tier_follows_how_many_must_haves_and_nice_to_haves_are_met(app, sample_jobs, ratings, expected):
    app.ingest(sample_jobs)

    assert _estimate(app, "Acme AI", ACME_REQUIREMENTS, ratings)["tier"] == expected


def test_synonyms_count_as_one_requirement_and_repeating_a_keyword_earns_nothing_more(app, sample_jobs):
    app.ingest(sample_jobs)
    requirements = [  # the posting names APIs three times, in three wordings
        {"kind": "must_have", "skill": "REST APIs", "quote": "Strong technical background: APIs"},
        {"kind": "nice_to_have", "skill": "developer platform",
         "quote": "Work closely with our API and integrations team on our developer platform."},
        {"kind": "must_have", "skill": "api", "quote": "Strong technical background: APIs"},
        {"kind": "nice_to_have", "skill": "Startup", "quote": "Startup experience (Series B)."},
    ]

    ats = _estimate(app, "Acme AI", requirements, _ratings(("APIs", "met", "arp_pm_1"), ("Startup", "not_met")))

    assert [(r["kind"], r["skill"]) for r in ats["requirements"]] == [("must_have", "APIs"), ("nice_to_have", "Startup")]
    assert (ats["percent"], ats["points"], ats["out_of"]) == (67, 2, 3)  # one Must-have met of 2 + 1 points


def test_credit_needs_evidence_from_the_fact_bank_or_the_rating_becomes_unknown(app, sample_jobs):
    app.ingest(sample_jobs)
    ratings = _ratings(("B2B", "met", "arp_spm_4"),
                       ("AI Agents", "met", "arp_spm_1", "acme_99"),  # acme_99 is no bullet of the Fact bank
                       ("Event-driven Architecture", "partly_met", "kafka_expert"),
                       ("Cloud", "met"),                              # credit claimed with no evidence at all
                       ("Payments", "met", "arp_spm_4"), ("Startup", "not_met"), ("Portuguese", "not_met"))

    ats = _estimate(app, "Acme AI", ACME_REQUIREMENTS, ratings)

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

    ats = _estimate(app, "Acme AI", requirements, ACME_RATINGS + _ratings(("Kubernetes", "not_met"), ("SQL", "met")))

    assert [r["skill"] for r in ats["requirements"]] == ["B2B", "AI Agents"]
    assert (ats["percent"], ats["tier"]) == (100, "B")


def test_the_requirement_analysis_is_reused_until_the_posting_text_changes(app, sample_jobs):
    app.ingest(sample_jobs)
    first = _estimate(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)
    other_reading = ACME_REQUIREMENTS[:2]  # what the AI would answer now, if it were asked again

    again = _estimate(app, "Acme AI", other_reading, _met(4, 3))  # same posting: only the ratings are new

    assert [r["skill"] for r in again["requirements"]] == [r["skill"] for r in first["requirements"]]
    assert (again["percent"], again["tier"]) == (100, "A")

    acme = _job(app, "Acme AI")
    app.tracker.update_job(acme["uid"], description=acme["description"] + "\n- Experience with Kafka.")
    changed = _estimate(app, "Acme AI", other_reading, _met(4, 3))

    assert [r["skill"] for r in changed["requirements"]] == ["B2B", "AI Agents"]


def test_without_an_ai_the_match_is_a_rough_keyword_coverage_estimate_with_no_tier(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()

    ats = ats_of(_job(app, "Acme AI"))

    # 11 taxonomy terms in the requirements (2 points each), 8 of them in the Fact bank; all 17 others (1 point each)
    assert (ats["percent"], ats["up_to"], ats["points"], ats["out_of"]) == (85, 85, 33, 39)
    assert (ats["tier"], ats["method"], ats["label"]) == (None, "rough", "Rough estimate (no AI)")
    assert [r["skill"] for r in ats["requirements"] if r["rating"] != "met"] == [
        "AI Product Management", "Generative AI", "SaaS"]  # SaaS: its verified list in the Fact bank is empty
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
    # DataGmbH is eligible, but its rules-based score of 61 is under the pre-filter of 65
    assert _matched(app) == {"Acme AI", "Trappy", "PayLatam", "BuildFast", "TimeZoneCo"}


INTERNAL_CODES = ["must_have", "nice_to_have", "partly_met", "not_met", "rough", "posting_hash"]


def _internal_codes(text: str) -> list[str]:
    return [code for code in INTERNAL_CODES if re.search(rf"\b{code}\b", text)]


def _ats_section(shown: str) -> list[str]:
    lines = shown.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("ATS match:"))
    end = next((i for i in range(start + 1, len(lines)) if lines[i] and not lines[i].startswith(" ")), len(lines))
    return lines[start:end]


def test_show_presents_the_ats_match_as_an_estimate_with_each_requirement_and_its_evidence(app, sample_jobs):
    app.ingest(sample_jobs)
    _estimate(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    shown = gmj_in_process("show", _job(app, "Acme AI")["uid"][:8])

    assert shown.exit_code == 0, shown.output
    ats = _ats_section(shown.output)
    assert ats[0] == "ATS match: 73%, up to 82% if the unknowns are met · Tier C · Estimate (±10)"
    assert ats[1:5] == [
        "  Must-haves (3 of 4 met):",
        '    + B2B: met — "5+ years of product management experience in B2B SaaS or fintech" '
        "(Fact bank: arp_spm_4, arp_pm_1)",
        '    + AI Agents: met — "Hands-on experience shipping LLM, AI agents or generative AI features" '
        "(Fact bank: arp_spm_1)",
        '    + Event-driven Architecture: met — "event-driven architecture" (Fact bank: arp_spm_5)']
    text = "\n".join(ats)
    assert '    ~ Cloud: partly met — "cloud (AWS)" (Fact bank: arp_pm_1)' in text
    assert "  Nice-to-haves (1 of 3 met):" in text
    assert '    - Startup: not met — "Startup experience (Series B)."' in text
    assert '    ? Portuguese: unknown — "Portuguese or Spanish is a plus"' in text
    assert "8 of 11 points" in text
    assert "not the employer's score" in text and "doesn't mean rejection" in text
    assert not _internal_codes(shown.output)


def test_show_labels_the_no_ai_match_a_rough_estimate_without_a_tier(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()

    shown = gmj_in_process("show", _job(app, "Acme AI")["uid"][:8])

    assert shown.exit_code == 0, shown.output
    ats = "\n".join(_ats_section(shown.output))
    assert ats.startswith("ATS match: 85% · Rough estimate (no AI)\n")
    assert "  From the posting's requirements, not in your Fact bank: AI Product Management, Generative AI, SaaS" in ats
    assert "Tier" not in ats and "Estimate (±10)" not in ats
    assert not _internal_codes(shown.output)


def _report_entry(report: str, company: str) -> list[str]:
    """A best Job's lines in the daily report: its headline line and the indented lines under it."""
    best = report.split("- Best opportunities:")[1].split("\n\n")[0].splitlines()
    start = next(i for i, line in enumerate(best) if f"[{company} — " in line)
    end = next((i for i in range(start + 1, len(best)) if best[i].startswith("  - ")), len(best))
    return best[start:end]


def test_the_daily_report_gives_each_best_job_its_ats_match_with_its_label(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()  # no AI: rough estimates
    _estimate(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    report = reports.daily(app).read_text(encoding="utf-8")

    assert "    - ATS match: 73%, up to 82% if the unknowns are met · Tier C · Estimate (±10)" in \
           _report_entry(report, "Acme AI")
    paylatam = [line for line in _report_entry(report, "PayLatam") if line.startswith("    - ATS match: ")]
    assert len(paylatam) == 1 and paylatam[0].endswith("% · Rough estimate (no AI)")


class BrokenAI(FakeAI):
    def complete_json(self, system, user, **kw):
        raise RuntimeError("the AI answered with something that isn't JSON")


def test_when_the_ai_cannot_read_the_requirements_the_rough_estimate_is_shown_and_says_why(app, sample_jobs):
    app.ingest(sample_jobs)
    uid = _job(app, "Acme AI")["uid"]
    app.llm = BrokenAI([], [])
    app.evaluate([uid], force=True)

    ats = ats_of(app.tracker.job(uid))

    assert (ats["percent"], ats["tier"], ats["label"]) == (85, None, "Rough estimate (no AI)")
    assert any("couldn't read the posting's requirements" in c for c in ats["caveats"])
