"""The Fit score follows the Candidate's Preferences: the weight of each component and the industries and signals
they favour. The shared defaults favour no industry."""
import yaml

from give_me_jobs.config import load_settings
from give_me_jobs.explanation import fit_of
from give_me_jobs.pipeline import App
from helpers import ROOT, gmj_in_process

COMPANY = "Company, product, and strategic alignment"


def _job(app, company):
    return next(r for r in app.tracker.jobs(where="company=?", params=(company,)))


def _component(fit, label):
    return next(c for c in fit["components"] if c["label"] == label)


def _evaluated(workspace, sample_jobs, fit_preferences=None) -> App:
    """Every sample Job (re)scored with these Fit Preferences (`scoring.fit`) as the local override, if any."""
    local = workspace / "config" / "settings.local.yaml"
    if fit_preferences is None:
        local.unlink(missing_ok=True)
    else:
        local.write_text(yaml.safe_dump({"scoring": {"fit": fit_preferences}}), encoding="utf-8")
    app = App(load_settings(workspace))
    app.ingest(sample_jobs)
    app.evaluate([r["uid"] for r in app.tracker.jobs()], force=True)
    return app


def test_the_shared_defaults_favour_no_industry(app, sample_jobs):
    shared = yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))
    app.ingest(sample_jobs)
    app.evaluate()

    fit = fit_of(_job(app, "Acme AI"))  # fintech, payments, B2B, SaaS, AI-native, a startup: none earns a bonus

    assert shared["scoring"]["fit"]["preferred_signals"] == []
    assert (_component(fit, COMPANY)["points"], fit["total"]) == (4.0, 91)


def test_preferred_signals_in_preferences_earn_points_in_the_candidates_own_words(workspace, sample_jobs):
    # "payments" names a keyword in any case; "back-office" is no keyword, so the posting's own words count
    app = _evaluated(workspace, sample_jobs, {"preferred_signals": ["payments", "B2B", "Healthcare", "back-office"]})

    acme, paylatam = fit_of(_job(app, "Acme AI")), fit_of(_job(app, "PayLatam"))

    assert (_component(acme, COMPANY)["points"], acme["total"]) == (10.0, 97)  # three of them: full points
    assert _component(acme, COMPANY)["found"] == [
        "the posting mentions industries and signals you prefer (payments, B2B, back-office)"]
    assert (_component(paylatam, COMPANY)["points"], paylatam["total"]) == (8.0, 87)  # two: payments and B2B


def test_the_explanation_says_why_no_industry_earned_points(workspace, sample_jobs):
    neutral = fit_of(_job(_evaluated(workspace, sample_jobs), "Acme AI"))
    unmatched = fit_of(_job(_evaluated(workspace, sample_jobs, {"preferred_signals": ["Healthcare"]}), "Acme AI"))

    assert _component(neutral, COMPANY)["lacking"] == [
        "you haven't set any preferred industries or signals in your Preferences"]
    assert neutral["lacking"][0]["text"] == (
        f"{COMPANY}: you haven't set any preferred industries or signals in your Preferences")
    assert _component(unmatched, COMPANY)["lacking"] == [
        "the posting mentions none of the industries and signals you prefer"]


def test_a_weight_changed_in_preferences_changes_the_fit_score(workspace, sample_jobs):
    # ten points move from the company component (4 of 10 earned) to ownership (full marks): 91 becomes 97
    app = _evaluated(workspace, sample_jobs, {"weights": {"pm_responsibilities": 35, "company_strategy": 0}})

    fit = fit_of(_job(app, "Acme AI"))

    assert [c["weight"] for c in fit["components"]] == [35, 20, 20, 15, 0, 10]
    assert [c["points"] for c in fit["components"]] == [35.0, 20.0, 18.5, 13.9, 0.0, 10.0]
    assert fit["total"] == 97


def test_weights_not_adding_up_to_100_are_scaled_and_the_explanation_shows_the_scaled_values(workspace, sample_jobs):
    doubled = fit_of(_job(_evaluated(workspace, sample_jobs, {"weights": {
        "pm_responsibilities": 50, "experience_seniority": 40, "technical_domain": 40, "ai_data_software": 30,
        "company_strategy": 20, "language_collaboration": 20}}), "Acme AI"))
    app = _evaluated(workspace, sample_jobs, {"weights": {"company_strategy": 20}})  # with the others: 110
    fit = fit_of(_job(app, "Acme AI"))

    assert ([c["weight"] for c in doubled["components"]], doubled["total"]) == ([25, 20, 20, 15, 10, 10], 91)
    # 110 scaled to 100 in whole points, the leftover points going to the largest remainders
    assert [c["weight"] for c in fit["components"]] == [23, 18, 18, 14, 18, 9]
    assert fit["total"] == 87
    assert "Your Fit weights in Preferences add up to 110, so they were scaled to add up to 100." in fit["caveats"]
    shown = gmj_in_process("show", _job(app, "Acme AI")["uid"][:8]).output
    assert "Product Management responsibilities and ownership  23 of 23 points" in shown
    assert "· Your Fit weights in Preferences add up to 110, so they were scaled to add up to 100." in shown


def test_a_typo_in_the_fit_preferences_cant_produce_nonsense_scores(workspace, sample_jobs):
    typos = fit_of(_job(_evaluated(workspace, sample_jobs, {
        "weights": {"pm_responsibilities": -25, "experience_seniority": "twenty"},  # the others add up to 55
        "preferred_signals": "payments"}), "Acme AI"))                              # one word, not a list
    zeros = fit_of(_job(_evaluated(workspace, sample_jobs, {"weights": {
        "pm_responsibilities": 0, "experience_seniority": 0, "technical_domain": 0, "ai_data_software": 0,
        "company_strategy": 0, "language_collaboration": 0}}), "Acme AI"))

    assert [c["weight"] for c in typos["components"]] == [0, 0, 37, 27, 18, 18]
    assert _component(typos, COMPANY)["points"] == 10.8  # payments: one preferred signal, 0.6 of its weight
    assert typos["caveats"][1:3] == [
        "These Fit weights in Preferences aren't numbers of 0 or more, so they count as 0: Product Management "
        "responsibilities and ownership, Experience and seniority alignment.",
        "Your Fit weights in Preferences add up to 55, so they were scaled to add up to 100."]
    assert [c["weight"] for c in zeros["components"]] == [17, 17, 17, 17, 16, 16]
    assert "Your Fit weights in Preferences add up to 0, so every part of the Fit score weighs the same." \
        in zeros["caveats"]


class RecordingAI:
    """An available AI that answers every scoring request with the same payload and keeps what it was sent."""
    unavailable_reason = None
    available = True

    def __init__(self, payload):
        self.payload, self.sent = payload, []

    def complete_json(self, system, user, **kw):
        self.sent.append(f"{system}\n{user}")
        return self.payload


AI_SCORES = {"scores": {"pm_responsibilities": 30, "experience_seniority": 18, "technical_domain": 9,
                        "ai_data_software": 12, "company_strategy": 4, "language_collaboration": 9},
             "remote_eligibility": "unclear", "eligibility_quote": ""}


def test_ai_scoring_is_held_to_the_weights_and_told_the_preferred_signals(workspace, sample_jobs):
    local = {"scoring": {"fit": {"weights": {"pm_responsibilities": 35, "company_strategy": 0},
                                 "preferred_signals": ["Healthcare", "Climate tech"]}}}  # in no posting or CV
    (workspace / "config" / "settings.local.yaml").write_text(yaml.safe_dump(local), encoding="utf-8")
    app = App(load_settings(workspace))
    app.ingest(sample_jobs)
    app.llm = ai = RecordingAI(AI_SCORES)
    app.evaluate([_job(app, "Acme AI")["uid"]])

    fit = fit_of(_job(app, "Acme AI"))

    assert [c["weight"] for c in fit["components"]] == [35, 20, 20, 15, 0, 10]
    assert [c["points"] for c in fit["components"]] == [30, 18, 9, 12, 0, 9]  # nothing above a component's weight
    assert (fit["total"], fit["method"]) == (78, "ai")
    assert "Healthcare" in ai.sent[0] and "Climate tech" in ai.sent[0]
