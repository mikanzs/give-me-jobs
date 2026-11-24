"""The Fit explanation: one stored shape per Job, the same on both scoring paths, rendered in plain words."""
import json
import sqlite3

from give_me_jobs import reports
from give_me_jobs.config import load_settings
from give_me_jobs.explanation import fit_of
from give_me_jobs.pipeline import App
from helpers import FakeAI, gmj_in_process, job_of, report_entry

COMPONENTS = [  # label and weight of each Fit component, as the Candidate reads them
    ("Product Management responsibilities and ownership", 25),
    ("Experience and seniority alignment", 20),
    ("Technical and domain alignment", 20),
    ("AI, data, and software product relevance", 15),
    ("Company, product, and strategic alignment", 10),
    ("Language and collaboration requirements", 10),
]


def test_an_evaluated_job_stores_a_fit_explanation_that_adds_up_to_its_score(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()

    fit = fit_of(job_of(app, "Acme AI"))

    assert (fit["total"], fit["band"], fit["method"]) == (91, "excellent", "rules")
    assert [(c["label"], c["weight"]) for c in fit["components"]] == COMPONENTS
    assert [c["points"] for c in fit["components"]] == [25.0, 20.0, 18.5, 13.9, 4.0, 10.0]
    assert fit["caveats"]


def test_each_band_word_follows_the_score(app, sample_jobs):  # shared defaults: no industry gets a bonus
    app.ingest(sample_jobs)
    app.evaluate()

    scored = {r["company"]: (r["stage"], r["fit_score"], fit_of(r)["band"]) for r in app.tracker.jobs()
              if r["fit_score"] is not None}

    assert scored == {"Acme AI": ("qualified", 91, "excellent"), "Trappy": ("review", 91, "excellent"),
                      "PayLatam": ("qualified", 83, "strong"), "BuildFast": ("qualified", 75, "strong"),
                      "TimeZoneCo": ("review", 73, "possible"), "DataGmbH": ("low_fit", 59, "low")}


def test_a_score_between_the_review_and_apply_thresholds_reads_possible(workspace, sample_jobs):
    (workspace / "config" / "settings.local.yaml").write_text("scoring:\n  review_threshold: 55\n", encoding="utf-8")
    app = App(load_settings(workspace))
    app.ingest(sample_jobs)
    app.evaluate()

    assert fit_of(job_of(app, "DataGmbH"))["band"] == "possible"  # 59: above review (55), below apply (75)


def test_strengths_are_the_components_earning_most_and_lacking_items_those_losing_most(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()

    fit = fit_of(job_of(app, "DataGmbH"))  # 59: strong on domain, weak on ownership, AI and the German requirement

    assert [s["component"] for s in fit["strengths"]] == ["technical_domain", "experience_seniority"]
    assert fit["strengths"][0]["text"] == "Technical and domain alignment: in both the posting and your CV: " \
                                          "Platform, SQL, Data Contracts"
    assert [x["component"] for x in fit["lacking"]] == ["pm_responsibilities", "ai_data_software",
                                                        "language_collaboration"]
    assert fit["lacking"][1]["text"] == "AI, data, and software product relevance: only 5.2 of 15 points"
    assert "german" in fit["lacking"][2]["text"]


AI_SCORES = {  # 74 in total: strong on ownership, seniority and AI; weak on domain and company
    "scores": {"pm_responsibilities": 22, "experience_seniority": 18, "technical_domain": 9, "ai_data_software": 12,
               "company_strategy": 4, "language_collaboration": 9},
    "top_reasons": [{"component": "pm_responsibilities", "text": "owns the AI platform roadmap end to end"},
                    {"component": "experience_seniority", "text": "a senior title, like your current role"}],
    "risks": [{"component": "technical_domain", "text": "no sign of MLOps tooling in your CV"}],
    "unmet_mandatory": ["hands-on MLOps experience"],
    "remote_eligibility": "unclear", "eligibility_quote": "",
}


def test_ai_scoring_gives_the_same_explanation_shape_with_strengths_and_lacking_items(app, sample_jobs):
    app.ingest(sample_jobs)
    acme, paylatam = job_of(app, "Acme AI")["uid"], job_of(app, "PayLatam")["uid"]
    app.llm = FakeAI(AI_SCORES)
    app.evaluate([acme])
    app.llm = FakeAI(available=False)
    app.evaluate([paylatam])

    ai, rules = fit_of(app.tracker.job(acme)), fit_of(app.tracker.job(paylatam))

    assert (ai["total"], ai["band"], ai["method"], rules["method"]) == (74, "possible", "ai", "rules")
    assert [c["points"] for c in ai["components"]] == [22, 18, 9, 12, 4, 9]
    assert [s["text"] for s in ai["strengths"]] == [
        "Product Management responsibilities and ownership: owns the AI platform roadmap end to end",
        "Experience and seniority alignment: a senior title, like your current role",
        "AI, data, and software product relevance: 12 of 15 points"]
    assert [x["text"] for x in ai["lacking"]] == [
        "A must-have you don't meet: hands-on MLOps experience",
        "Technical and domain alignment: no sign of MLOps tooling in your CV",
        "Company, product, and strategic alignment: only 4 of 10 points"]
    assert sorted(ai) == sorted(rules)
    assert [sorted(c) for c in ai["components"]] == [sorted(c) for c in rules["components"]]
    assert ai["caveats"] != rules["caveats"]  # each says what its own method can't do


INTERNAL_CODES = ["pm_responsibilities", "experience_seniority", "technical_domain", "ai_data_software",
                  "company_strategy", "language_collaboration", "heuristic", "llm", "excellent", "possible"]


def _fit_section(shown: str) -> list[str]:
    lines = shown.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("Fit score:"))
    end = next((i for i in range(start + 1, len(lines)) if lines[i] and not lines[i].startswith(" ")), len(lines))
    return lines[start:end]


def test_show_explains_the_fit_score_in_plain_words(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()

    shown = gmj_in_process("show", job_of(app, "DataGmbH")["uid"][:8])

    assert shown.exit_code == 0, shown.output
    fit = _fit_section(shown.output)
    assert fit[0] == "Fit score: 59/100 · Low (rules-based scoring)"
    text = "\n".join(fit)
    assert "+ Technical and domain alignment: in both the posting and your CV: Platform, SQL, Data Contracts" in text
    assert "- AI, data, and software product relevance: only 5.2 of 15 points" in text
    assert "Product Management responsibilities and ownership" in text and "8.9 of 25 points" in text
    assert "recruiter's judgement" in text
    assert not [code for code in INTERNAL_CODES if code in shown.output]


def test_show_explains_a_job_scored_before_explanations_from_its_stored_breakdown(workspace):
    _old_tracker(workspace)

    shown = gmj_in_process("show", "0ldj0b00")

    assert shown.exit_code == 0, shown.output
    fit = "\n".join(_fit_section(shown.output))
    assert fit.startswith("Fit score: 86/100 · Excellent (rules-based scoring)")
    assert "Product Management responsibilities and ownership" in fit and "22 of 25 points" in fit
    assert not [code for code in INTERNAL_CODES if code in shown.output]


def test_the_daily_report_gives_each_best_job_its_band_strengths_and_lacking_items(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()

    report = reports.daily(app).read_text(encoding="utf-8")

    acme = report_entry(report, "Acme AI")
    assert acme[0].startswith("  - 91 Excellent · [Acme AI — Senior Product Manager, AI Platform]")
    assert acme[0].endswith(") · Hires where you live · Qualified")  # its Eligibility and stage, in plain words
    assert acme[1] == ("    - Strengths: Product Management responsibilities and ownership: the posting describes "
                       "real product ownership (Product Strategy, Roadmapping, Product Discovery, "
                       "Prioritization, Go-to-Market); Experience and seniority alignment: 20 of 20 points")
    assert acme[2] == ("    - Lacking: Company, product, and strategic alignment: you haven't set any "
                       "preferred industries or signals in your Preferences; Technical and domain "
                       "alignment: required by the posting, not proven by your Fact bank: SaaS")
    best = report.split("- Best opportunities:")[1].split("\n\n")[0]
    assert not [code for code in ("ELIGIBLE", "LIKELY", "UNCLEAR", "stage:", "prepared") if code in best]


def test_the_daily_report_names_a_job_with_a_submitted_application_and_a_ready_one_in_the_glossarys_words(
        app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    acme, paylatam = job_of(app, "Acme AI"), job_of(app, "PayLatam")
    app.tracker.record_application(acme["uid"], submission_status="Submitted", current_status="Applied")
    app.tracker.update_job(acme["uid"], stage="applied")
    app.tracker.update_job(paylatam["uid"], stage="prepared")

    report = reports.daily(app).read_text(encoding="utf-8")

    assert report_entry(report, "Acme AI")[0].endswith(" · Submitted")
    assert report_entry(report, "PayLatam")[0].endswith(" · Ready")


OLD_JOBS_TABLE = """CREATE TABLE jobs (
  uid TEXT PRIMARY KEY, source TEXT, external_id TEXT, company TEXT, title TEXT,
  url TEXT, apply_url TEXT, location TEXT, workplace TEXT, published_at TEXT,
  discovered_at TEXT, ats TEXT, description TEXT, tags TEXT, salary TEXT,
  dedupe_key TEXT, stage TEXT DEFAULT 'new', eligibility TEXT, eligibility_evidence TEXT, role_tier TEXT,
  fit_score INTEGER, fit_breakdown TEXT, fit_reasons TEXT, fit_method TEXT,
  cv_assessment TEXT, cv_report TEXT, cv_version TEXT, cover_letter TEXT, flags TEXT,
  is_active INTEGER DEFAULT 1, active_checked_at TEXT, notes TEXT
)"""  # the jobs table as trackers created before Fit explanations have it
OLD_BREAKDOWN = {"pm_responsibilities": 22.0, "experience_seniority": 18.0, "technical_domain": 16.0,
                 "ai_data_software": 12.0, "company_strategy": 8.0, "language_collaboration": 10.0}


def _old_tracker(workspace) -> None:
    """A tracker from before Fit explanations, holding one Job scored back then (86, rules-based)."""
    db = sqlite3.connect(workspace / "data" / "tracker.db")
    db.execute(OLD_JOBS_TABLE)
    db.execute("INSERT INTO jobs (uid, source, company, title, url, stage, eligibility, fit_score, fit_breakdown, "
               "fit_method, discovered_at, flags) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
               ("0ldj0b0000000001", "greenhouse", "Earlier Co", "Senior Product Manager", "https://example.com/1",
                "qualified", "ELIGIBLE", 86, json.dumps(OLD_BREAKDOWN), "heuristic", "2026-11-01", "[]"))
    db.commit()
    db.close()


def test_a_tracker_from_before_explanations_keeps_its_scores_and_explains_new_ones(workspace, sample_jobs):
    _old_tracker(workspace)
    app = App(load_settings(workspace))

    app.ingest(sample_jobs[:1])
    app.evaluate()

    earlier = app.tracker.job("0ldj0b0000000001")
    assert (earlier["stage"], earlier["fit_score"]) == ("qualified", 86)
    assert fit_of(job_of(app, "Acme AI"))["total"] == 91
