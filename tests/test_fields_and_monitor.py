from pathlib import Path

import yaml

from give_me_jobs.apply.fields import BLOCK, CHECK, FILL, SELECT, SKIP, UPLOAD, Context, Field, resolve, sensitive
from give_me_jobs.checks import knockout
from give_me_jobs.filters.eligibility import Eligibility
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
    return Context(answers=base, contact=contact, cv_path="cv.docx", cover_path=kw.get("cover"),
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
    assert resolve(F("How many years of product management experience do you have?"),
                   ctx({"identity.years_pm_experience": 7})).value == "7"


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


# ---------------------------------------------------------------- board-design 07: the six answers nothing read
def test_pronouns_are_filled_in_once_given_and_otherwise_never_guessed():
    asked = F("Pronouns", required=False)
    assert resolve(asked, ctx()).action == SKIP  # unknown: an optional question is left alone
    required = F("Your pronouns", tag="select", options=["she/her", "he/him", "they/them", "Prefer not to say"])
    assert (resolve(required, ctx()).action, resolve(required, ctx()).value) == (SELECT, "Prefer not to say")

    given = ctx({"identity.pronouns": "she/her"})
    r = resolve(asked, given)
    assert (r.action, r.value, r.sensitive) == (FILL, "she/her", False)  # not sensitive: the Candidate's own words
    assert resolve(required, given).value == "she/her"


def test_pronouns_are_never_sensitive_answered_or_not_and_demographics_always_are():
    for question in ("Pronouns", "Your pronouns", "What are your pronouns?"):
        assert not sensitive(question), question
        for answers in (None, {"identity.pronouns": "she/her"}):
            for field in (F(question), F(question, required=False),
                          F(question, tag="select", options=["she/her", "he/him", "Prefer not to say"])):
                assert not resolve(field, ctx(answers)).sensitive, (question, answers, field)
    for question in ("Gender", "Race/Ethnicity", "Veteran status", "Do you identify as transgender?"):
        assert sensitive(question), question


YES_NO = {  # a form question -> the answer it reads
    "Do you have a CNPJ?": "work_eligibility.has_cnpj",
    "Do you have an active CNPJ (registered company in Brazil)?": "work_eligibility.has_cnpj",
    "Are you open to being hired through an employer of record (EOR)?": "work_eligibility.open_to_eor",
    "Would you work with us through an EOR such as Deel?": "work_eligibility.open_to_eor",
    "Are you willing to travel?": "work_eligibility.willing_to_travel",
    "This role requires travel up to 20% of the time. Are you able to travel?": "work_eligibility.willing_to_travel",
}


def test_cnpj_eor_and_travel_wait_for_the_candidate_until_answered_and_then_use_their_answer():
    for question, key in YES_NO.items():
        unknown = resolve(F(question), ctx())
        assert (unknown.action, unknown.sensitive) == (BLOCK, True), question  # never guessed
        for answer, said in ((True, "Yes"), (False, "No")):
            others = {k: (not answer) for k in set(YES_NO.values()) - {key}}  # the other answers say the opposite
            r = resolve(F(question, tag="select", options=["Yes", "No"]), ctx({key: answer, **others}))
            assert (r.action, r.value, r.sensitive) == (SELECT, said, True), (question, answer)


def test_being_open_to_contract_work_still_reads_the_contractor_answer():
    r = resolve(F("Are you open to working as an independent contractor (PJ)?"),
                ctx({"work_eligibility.open_to_contractor_pj": True, "work_eligibility.has_cnpj": False}))
    assert r.value == "Yes"


def pay(**answers):
    return ctx({f"compensation.{k}": v for k, v in answers.items()})


def test_a_salary_number_or_range_uses_the_minimum_and_target_in_their_currency_per_year():
    given = pay(currency="USD", expected_min=60000, expected_target=75000, expected_text="USD 6,000 a month")

    assert resolve(F("Minimum expected annual salary (USD)", type="number"), given).value == "60000"
    assert resolve(F("Desired annual salary in USD", type="number"), given).value == "75000"
    assert resolve(F("Target salary (USD per year)", type="number"), given).value == "75000"
    assert resolve(F("Target yearly compensation, US$", type="number"), given).value == "75000"
    assert resolve(F("Salary per annum (USD)", type="number"), given).value == "75000"
    r = resolve(F("Salary range expectation (USD, per year)"), given)
    assert (r.action, r.value, r.sensitive) == (FILL, "USD 60,000 to 75,000 per year", True)
    assert resolve(F("What is your minimum yearly salary expectation in dollars?"), given).value == (
        "USD 60,000 per year")
    assert resolve(F("What are your salary expectations?"), given).value == "USD 6,000 a month"  # asked in words
    assert resolve(F("Salary currency", tag="select", options=["BRL", "EUR", "USD"]), given).value == "USD"


def test_a_salary_number_in_portuguese_names_the_year_its_own_way():
    given = pay(currency="BRL", expected_min=180000, expected_target=220000)
    assert resolve(F("Pretensão salarial anual (R$)", type="number"), given).value == "220000"
    assert resolve(F("Pretensão salarial mínima em reais, ao ano", type="number"), given).value == "180000"
    assert resolve(F("Pretensão salarial máxima anual (R$)", type="number"), given).action == BLOCK


def test_a_salary_number_is_never_guessed():
    for answers in ({}, {"currency": "USD"}, {"expected_min": 60000, "expected_target": 75000},
                    {"currency": "USD", "expected_min": 60000}):
        r = resolve(F("Salary range expectation (USD, per year)"), pay(**answers))
        assert (r.action, r.sensitive) == (BLOCK, True), answers
    given = pay(currency="USD", expected_min=60000, expected_target=75000, expected_text="USD 6,000 a month")
    for question in ("Expected annual salary in BRL", "Desired monthly salary in USD", "Hourly rate expectation (USD)",
                     "Desired annual salary",  # no currency named
                     "Target salary (USD)",  # no period named
                     "Salary range expectation (per year)", "What is your minimum salary expectation?",
                     "Maximum annual salary (USD)", "What is the max yearly salary you expect, in USD?",
                     "Expected salary per year in Canadian dollars"):  # USD and CAD both read: not sure which
        r = resolve(F(question, type="number"), given)
        assert (r.action, r.sensitive) == (BLOCK, True), question
    for question in ("Salary range expectation (per year)", "What is your minimum salary expectation?",
                     "Target salary (USD)", "Maximum annual salary (USD)"):  # a range or an amount, in a text field
        r = resolve(F(question), given)
        assert (r.action, r.sensitive) == (BLOCK, True), question
    assert resolve(F("Salary currency"), pay()).action == BLOCK


def test_years_of_product_experience_come_only_from_the_application_answers():
    asked = F("How many years of product management experience do you have?")
    answered = resolve(asked, ctx({"identity.years_pm_experience": 9}))  # forms no longer see the CV's dates at all
    assert (answered.action, answered.value) == (FILL, "9")  # the Candidate decides what a form states
    assert "Application answers" in answered.reason  # where the number came from
    unanswered = resolve(asked, ctx())
    assert (unanswered.action, unanswered.value) == (BLOCK, None)  # never the CV's dates: the form waits


def test_a_form_states_the_years_the_minimum_years_check_read():
    asked = F("How many years of product management experience do you have?")
    posting = "Requirements:\n- 5+ years of product management experience."
    # answer -> (the knockout's status, what the form states); None: the form waits for the Candidate
    cases = {8: ("pass", "8"), "8": ("pass", "8"), "8 years": ("pass", "8"), "8+": ("pass", "8"),
             "8+ years": ("pass", "8"), 3: ("fail", "3"),
             None: ("unknown", None), "eight": ("unknown", None),
             # never a number the Candidate didn't state: the form waits and the check asks
             "since 2019": ("unknown", None), "5-7 years": ("unknown", None), "123": ("unknown", None),
             4.9: ("unknown", None), "4.9": ("unknown", None), -1: ("unknown", None)}
    for answer, expected in cases.items():
        given = ctx({"identity.years_pm_experience": answer})
        check = next(i for i in knockout(posting, given.answers, Eligibility("ELIGIBLE"))["items"]
                     if i["kind"] == "minimum_years")
        assert (check["status"], resolve(asked, given).value) == expected, answer
