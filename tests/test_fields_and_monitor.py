from pathlib import Path

import yaml

from give_me_jobs.apply.fields import BLOCK, CHECK, FILL, SELECT, SKIP, UPLOAD, Context, Field, resolve
from give_me_jobs.monitor.email_monitor import classify, linkedin_leads, match_application

EXAMPLE_ANSWERS = Path(__file__).resolve().parents[1] / "profile.example" / "application_answers.yaml"


def ctx(answers=None, **kw):
    base = yaml.safe_load(EXAMPLE_ANSWERS.read_text(encoding="utf-8"))
    if answers:
        for k, v in answers.items():
            a, b = k.split(".")
            base[a][b] = v
    contact = {"full_name": "Marina Costa Ventura", "first_name": "Marina", "last_name": "Ventura",
               "email": "x@y.com", "phone": "+55", "linkedin": "https://linkedin.com/in/x"}
    return Context(answers=base, contact=contact, years_pm=6, cv_path="cv.docx", cover_path=kw.get("cover"),
                   source="greenhouse", approved=kw.get("approved", {}), free_text=None)


def F(label, required=True, tag="input", type="text", options=None):
    return Field(idx="1", tag=tag, type=type, label=label, required=required, options=options or [])


def test_identity_fields():
    c = ctx()
    assert resolve(F("First Name *"), c).value == "Marina"
    assert resolve(F("Last Name"), c).value == "Ventura"
    assert resolve(F("Email"), c).value == "x@y.com"
    assert resolve(F("LinkedIn Profile"), c).action == FILL
    assert resolve(F("Resume/CV", type="file"), c).action == UPLOAD
    assert resolve(F("How many years of product management experience do you have?"), c).value == "6"


def test_linkedin_comes_from_the_application_answers_and_else_from_the_cv():
    from_cv = ctx()
    assert resolve(F("LinkedIn Profile"), from_cv).value == "https://linkedin.com/in/x"
    assert resolve(F("Website", required=True), from_cv).value == "https://linkedin.com/in/x"

    answered = ctx({"identity.linkedin_url": "https://www.linkedin.com/in/marina-ventura-example"})
    assert resolve(F("LinkedIn Profile"), answered).value == "https://www.linkedin.com/in/marina-ventura-example"
    assert resolve(F("LinkedIn URL", required=False), answered).value == (
        "https://www.linkedin.com/in/marina-ventura-example")
    assert resolve(F("Website", required=True), answered).value == (
        "https://www.linkedin.com/in/marina-ventura-example")


def test_sensitive_fields_block_until_answered():
    c = ctx()
    for q in ["Will you now or in the future require visa sponsorship?",
              "Are you legally authorized to work in the United States?",
              "What are your salary expectations?",
              "Are you willing to relocate?",
              "Have you ever been convicted of a felony?"]:
        assert resolve(F(q), c).action == BLOCK, q
    c2 = ctx({"compensation.expected_text": "USD 6,000/month"})
    assert resolve(F("What are your salary expectations?"), c2).value == "USD 6,000/month"


def test_demographics_never_auto_filled():
    c = ctx()
    assert resolve(F("Gender", required=False, tag="select", options=["Male", "Female", "Decline to self-identify"]), c).action == SKIP
    r = resolve(F("Race/Ethnicity", required=True, tag="select", options=["Asian", "I don't wish to answer"]), c)
    assert r.action == SELECT and "wish" in r.value
    assert resolve(F("Veteran status", required=True, tag="select", options=["Yes", "No"]), c).action == BLOCK


def test_consent_and_marketing():
    c = ctx()
    assert resolve(F("I agree to the privacy policy", type="checkbox"), c).action == BLOCK
    c2 = ctx({"consents.accept_privacy_policy_to_apply": True})
    assert resolve(F("I agree to the privacy policy", type="checkbox"), c2).action == CHECK
    assert resolve(F("Subscribe me to job alerts and the talent community", type="checkbox", required=False), c2).action == SKIP


def test_open_question_without_llm_blocks():
    assert resolve(F("Why do you want to work at Acme? Tell us about it.", tag="textarea"), ctx()).action == BLOCK
    approved = {"why do you want to work at acme? tell us about it.": "Because..."}
    assert resolve(F("Why do you want to work at Acme? Tell us about it.", tag="textarea"), ctx(approved=approved)).value == "Because..."


def test_email_classification():
    assert classify("Your application to Acme", "Thank you for applying to Acme AI!") == "confirmation"
    assert classify("Update", "Unfortunately we decided to move forward with other candidates.") == "rejection"
    assert classify("Next steps", "We'd love to schedule an interview. Here is my Calendly.") == "interview"
    assert classify("Case", "Please complete the take-home assessment") == "assessment"
    assert classify("Lunch?", "see you") is None


def test_email_matching_and_leads():
    apps = [{"company": "Acme AI", "application_date": "2026-11-20", "job_uid": "a"},
            {"company": "PayLatam", "application_date": "2026-11-21", "job_uid": "b"}]
    assert match_application(apps, "no-reply@greenhouse-mail.io", "Thanks for applying to Acme AI", "")["job_uid"] == "a"
    assert match_application(apps, "talent@paylatam.com", "Hello", "")["job_uid"] == "b"
    assert linkedin_leads("see https://www.linkedin.com/comm/jobs/view/4012345678/?x=1") == ["https://www.linkedin.com/jobs/view/4012345678/"]
