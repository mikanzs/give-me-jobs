"""The three separate checks next to the ATS match: the Knockout check, title & seniority, and CV readability. Each is
shown on its own and never averaged into the percent. The AI, when one is used, is faked."""
from give_me_jobs.ats_match import ats_of
from give_me_jobs.config import load_settings
from give_me_jobs.pipeline import App
from helpers import (ACME_RATINGS, ACME_REQUIREMENTS, PAYMENTS_PM, answering, ats_ai, cv_at, gmj_in_process,
                     met, oversized_cv, posted, report_entry)


def _item(knockout, kind):
    return next(i for i in knockout["items"] if i["kind"] == kind)


def test_a_knockout_whose_application_answer_is_unknown_is_unknown_and_points_to_that_answer(app):
    ats = posted(app, PAYMENTS_PM + "\n- You must be authorized to work in Brazil.")

    knockout = ats["checks"]["knockout"]
    assert knockout["status"] == "unknown"
    item = _item(knockout, "work_authorization")
    assert (item["status"], item["answer_key"], item["answer"]) == (
        "unknown", "work_eligibility.authorized_to_work_in_brazil", None)
    assert item["quote"] == "You must be authorized to work in Brazil."


CONDITIONAL_FAILURE = "likely auto-rejected if this employer set that question"


def test_an_answer_contradicting_a_knockout_fails_it_as_a_likely_auto_rejection_if_the_employer_set_the_question(
        workspace):
    app = answering(workspace, authorized_to_work_in_brazil=False)

    ats = posted(app, PAYMENTS_PM + "\n- You must be authorized to work in Brazil.")

    knockout = ats["checks"]["knockout"]
    item = _item(knockout, "work_authorization")
    assert (knockout["status"], item["status"], item["answer"]) == ("fail", "fail", "No")
    assert CONDITIONAL_FAILURE in item["detail"] and CONDITIONAL_FAILURE in knockout["summary"]
    assert "rejected" not in knockout["summary"].replace(CONDITIONAL_FAILURE, "")  # never a flat verdict


def test_an_answer_meeting_a_knockout_passes_it(workspace):
    app = answering(workspace, authorized_to_work_in_brazil=True)

    ats = posted(app, PAYMENTS_PM + "\n- You must be authorized to work in Brazil.")

    item = _item(ats["checks"]["knockout"], "work_authorization")
    assert (item["status"], item["answer"]) == ("pass", "Yes")


def _sample(app, company):
    row = next(r for r in app.tracker.jobs(where="company=?", params=(company,)))
    return ats_of(row)


def test_where_you_live_is_resolved_from_the_jobs_eligibility(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()

    hires_in_latam = _item(_sample(app, "Acme AI")["checks"]["knockout"], "location")
    only_likely = _item(_sample(app, "TimeZoneCo")["checks"]["knockout"], "location")  # remote, a UTC-3 overlap

    assert (hires_in_latam["status"], hires_in_latam["answer_key"]) == ("pass", None)
    assert "Remote - LATAM" in hires_in_latam["quote"]
    assert (only_likely["status"], only_likely["answer_key"]) == ("unknown", None)
    assert "UTC-3 time zone" in only_likely["quote"]


def _languages(knockout):
    return [(i["quote"], i["status"], i["answer_key"], i["answer"]) for i in knockout["items"] if i["kind"] == "language"]


def test_a_required_language_is_resolved_from_the_language_level_answers_and_a_plus_is_no_knockout(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()

    # Acme AI: "Excellent English; Portuguese or Spanish is a plus."  DataGmbH: "Fluent German required."
    assert _languages(_sample(app, "Acme AI")["checks"]["knockout"]) == [
        ("Excellent English", "pass", "identity.english_level", "Fluent")]
    german = _sample(app, "DataGmbH")["checks"]["knockout"]
    assert _languages(german) == [("Fluent German required.", "unknown", "identity.german_level", None)]
    assert german["status"] == "unknown"


def test_a_language_answered_below_the_level_the_posting_requires_fails_and_one_of_two_alternatives_is_enough(app):
    ats = posted(app, PAYMENTS_PM + "\n- Fluent Spanish is required.\n- Portuguese or Spanish is mandatory.")

    assert _languages(ats["checks"]["knockout"]) == [
        ("Fluent English and Portuguese.", "pass", "identity.english_level", "Fluent"),
        ("Fluent English and Portuguese.", "pass", "identity.portuguese_level", "Native"),
        ("Fluent Spanish is required.", "fail", "identity.spanish_level", "Intermediate"),
        ("Portuguese or Spanish is mandatory.", "pass", "identity.portuguese_level", "Native")]
    assert ats["checks"]["knockout"]["status"] == "fail"


def test_words_that_only_look_like_knockouts_are_not_knockouts(app):
    ats = posted(app, PAYMENTS_PM + "\n- Experience with hybrid cloud infrastructure is required."
                                      "\n- Experience with license management is required."
                                      "\n- Strong SQL skills and a valid PMP certification are required."
                                      "\n- Built native apps with alternative payment methods; Spanish required.")

    items = ats["checks"]["knockout"]["items"]
    assert "on_site_or_relocation" not in {i["kind"] for i in items}
    assert [i["answer_key"] for i in items if i["kind"] == "licence_or_certification"] == [
        "licences_and_certifications.PMP"]
    spanish = next(i for i in items if i["answer_key"] == "identity.spanish_level")
    assert spanish["status"] == "pass"  # no level asked: the example candidate's Intermediate is enough


ASKS_TWELVE = PAYMENTS_PM.replace("4+ years as a Product Manager", "12+ years as a Product Manager")


def test_minimum_years_are_resolved_only_from_the_years_in_your_application_answers(workspace, sample_jobs):
    # the example candidate's Fact bank dates show 8 years in product, but no Application answer gives them yet
    unanswered = _item(posted(App(load_settings(workspace)), PAYMENTS_PM)["checks"]["knockout"], "minimum_years")
    app = answering(workspace, "identity", years_pm_experience=8)
    app.ingest(sample_jobs)
    app.evaluate()

    five = _item(_sample(app, "Acme AI")["checks"]["knockout"], "minimum_years")
    twelve = _item(posted(app, ASKS_TWELVE, title="Senior Product Manager")["checks"]["knockout"], "minimum_years")

    assert (unanswered["status"], unanswered["answer_key"], unanswered["answer"]) == (
        "unknown", "identity.years_pm_experience", None)
    assert "answer your years of experience in product in your Application answers" in unanswered["detail"]
    assert (five["status"], five["quote"]) == ("pass", "5+ years of product management experience in B2B SaaS or fintech.")
    assert (twelve["status"], twelve["quote"]) == ("fail", "12+ years as a Product Manager in fintech, payments or "
                                                           "financial infrastructure.")
    assert CONDITIONAL_FAILURE in twelve["detail"]
    assert five["answer"] == twelve["answer"] == "8"


def test_a_time_zone_overlap_passes_from_your_time_zone_or_else_needs_your_hours_overlap_answer(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    pacific = posted(app, PAYMENTS_PM + "\n- You will work Pacific time hours, with at least 4 hours of overlap.")

    utc_range = _item(_sample(app, "TimeZoneCo")["checks"]["knockout"], "timezone")  # "Team overlaps UTC-3 to UTC-5."
    pt = _item(pacific["checks"]["knockout"], "timezone")

    assert (utc_range["status"], utc_range["answer_key"], utc_range["answer"]) == (
        "pass", "identity.timezone", "America/Sao_Paulo (UTC-3)")
    assert (pt["status"], pt["answer_key"], pt["answer"]) == ("unknown", "availability.hours_overlap", None)
    assert 'under "availability", "hours_overlap"' in pt["detail"]


def test_a_time_zone_answer_may_name_the_zone_instead_of_its_utc_offset(workspace):
    app = answering(workspace, "identity", timezone="BRT")

    ats = posted(app, PAYMENTS_PM + "\n- Our team works between UTC-5 and UTC-3.")

    assert _item(ats["checks"]["knockout"], "timezone")["status"] == "pass"


def test_on_site_work_or_relocation_is_resolved_from_your_relocation_answer(workspace):
    on_site = PAYMENTS_PM + "\n- Quarterly on-site visits to our Lisbon office are required."
    unanswered = _item(posted(App(load_settings(workspace)), on_site)["checks"]["knockout"], "on_site_or_relocation")
    app = answering(workspace, willing_to_relocate=False)

    declined = _item(posted(app, on_site, title="Senior Product Manager")["checks"]["knockout"],
                     "on_site_or_relocation")

    assert (unanswered["status"], unanswered["answer_key"]) == ("unknown", "work_eligibility.willing_to_relocate")
    assert unanswered["quote"] == "Quarterly on-site visits to our Lisbon office are required."
    assert (declined["status"], declined["answer"]) == ("fail", "No")


def test_a_required_licence_or_certification_counts_only_from_the_application_answers(workspace):
    app = answering(workspace, "licences_and_certifications", PMP=False)

    ats = posted(app, PAYMENTS_PM + "\n- A valid PMP certification is required.\n"
                                      "- Certified Scrum Product Owner (CSPO) certification is mandatory.")

    pmp, cspo = [i for i in ats["checks"]["knockout"]["items"] if i["kind"] == "licence_or_certification"]
    assert (pmp["status"], pmp["answer_key"], pmp["answer"]) == ("fail", "licences_and_certifications.PMP", "No")
    # the Fact bank lists the CSPO, but only an Application answer resolves a knockout
    assert (cspo["status"], cspo["answer_key"], cspo["answer"]) == ("unknown", "licences_and_certifications.CSPO", None)


def test_a_posting_that_wont_sponsor_a_visa_is_resolved_from_your_sponsorship_answer(workspace):
    no_sponsorship = PAYMENTS_PM + "\n- We are unable to sponsor visas for this role."
    unanswered = _item(posted(App(load_settings(workspace)), no_sponsorship)["checks"]["knockout"],
                       "work_authorization")
    app = answering(workspace, requires_sponsorship_for_brazil=True)

    needs_one = _item(posted(app, no_sponsorship, title="Senior Product Manager")["checks"]["knockout"],
                      "work_authorization")

    assert (unanswered["status"], unanswered["answer_key"]) == (
        "unknown", "work_eligibility.requires_sponsorship_for_brazil")
    assert (needs_one["status"], needs_one["answer"]) == ("fail", "Yes")


def test_title_and_seniority_compare_the_postings_level_with_your_cv_title_as_written(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()

    same_level = _sample(app, "Acme AI")["checks"]["title"]        # "Senior Product Manager, AI Platform"
    one_below = _sample(app, "PayLatam")["checks"]["title"]        # "Product Manager, Payments Platform"
    other_role = _sample(app, "BuildFast")["checks"]["title"]      # "Product Builder"

    assert (same_level["status"], same_level["your_title"], same_level["posting_level"]) == (
        "aligned", "Senior Product Manager", "senior")
    assert (same_level["years_required"], same_level["years"]) == (5, app.profile.years_pm)
    assert (one_below["status"], one_below["posting_level"]) == ("aligned", "mid")
    assert "one level below" in one_below["detail"]
    assert other_role["status"] == "aligned"
    assert 'None of your CV titles names this role ("Product Builder")' in other_role["detail"]


def test_a_title_a_level_up_or_a_few_years_short_is_a_stretch_and_further_is_a_mismatch(app):
    years = app.profile.years_pm
    shown = {title: posted(app, PAYMENTS_PM.replace("4+ years", f"{need}+ years"), title=title)["checks"]["title"]
             for title, need in [("Staff Product Manager", 4), ("Head of Product", 4),
                                 ("Associate Product Manager", 2), ("Senior Product Manager, Payouts", years + 2),
                                 ("Senior Product Manager, Settlement", years + 4)]}

    assert {title: check["status"] for title, check in shown.items()} == {
        "Staff Product Manager": "stretch",                  # one level above
        "Head of Product": "mismatch",                       # two levels above
        "Associate Product Manager": "mismatch",             # two levels below
        "Senior Product Manager, Payouts": "stretch",        # two years short
        "Senior Product Manager, Settlement": "mismatch"}    # four years short
    assert f"you have {years} in product" in shown["Senior Product Manager, Settlement"]["detail"]


def _statuses(readability):
    return {i["name"]: i["status"] for i in readability["items"]}


def test_a_clean_pdf_cv_under_the_size_limit_has_a_low_risk_of_not_being_scored(app):
    readability = posted(app, PAYMENTS_PM)["checks"]["readability"]

    assert (readability["status"], readability["file"]) == ("low", "master_cv.pdf")
    assert readability["summary"] == "low risk of not being scored"
    assert readability["limits"] == {"formats": ["pdf", "docx"], "max_mb": 2.5, "source": "general rules"}
    statuses = _statuses(readability)
    assert {"single_column", "no_tables_or_text_boxes", "no_images", "headers_footers", "file_format",
            "file_size"} <= set(statuses)
    assert set(statuses.values()) == {"pass"}


def test_a_cv_in_a_format_the_system_may_not_read_or_over_the_size_limit_has_a_high_risk_of_not_being_scored(
        workspace):
    pdf = (workspace / "profile" / "master_cv.pdf").read_bytes()
    (workspace / "profile" / "cv.txt").write_text("Senior Product Manager\n", encoding="utf-8")
    (workspace / "profile" / "big_cv.pdf").write_bytes(pdf + b"\n%" + b"0" * (3 * 1024 * 1024) + b"\n")

    as_text = posted(cv_at(workspace, "cv.txt"), PAYMENTS_PM)["checks"]["readability"]
    too_big = posted(cv_at(workspace, "big_cv.pdf"), PAYMENTS_PM, title="Senior Product Manager")["checks"][
        "readability"]

    assert (as_text["status"], _statuses(as_text)["file_format"]) == ("high", "fail")
    assert as_text["summary"].startswith("high risk of not being scored")
    assert (too_big["status"], _statuses(too_big)["file_size"], _statuses(too_big)["file_format"]) == (
        "high", "fail", "pass")
    assert "3.1 MB" in next(i["detail"] for i in too_big["items"] if i["name"] == "file_size")


def test_layout_warnings_give_some_risk_of_not_being_scored(workspace):
    import docx
    cv = docx.Document()
    for heading in ("Summary", "Experience", "Education", "Skills"):
        cv.add_paragraph(heading)
        cv.add_paragraph("Product work on payments platforms and APIs for merchants across Brazil. " * 4)
    cv.add_table(rows=2, cols=2).cell(0, 0).text = "Skills"
    cv.save(str(workspace / "profile" / "cv.docx"))

    readability = posted(cv_at(workspace, "cv.docx"), PAYMENTS_PM)["checks"]["readability"]

    assert readability["status"] == "some"
    assert readability["summary"].startswith("some risk of not being scored")
    assert _statuses(readability)["no_tables_or_text_boxes"] == "warn"


def test_the_daily_report_names_recurring_parsing_warnings_in_plain_words(workspace):
    import docx
    from give_me_jobs import reports
    cv = docx.Document()
    for heading in ("Summary", "Experience", "Education", "Skills"):
        cv.add_paragraph(heading)
        cv.add_paragraph("Product work on payments platforms and APIs for merchants across Brazil. " * 4)
    cv.add_table(rows=2, cols=2).cell(0, 0).text = "Skills"
    cv.save(str(workspace / "profile" / "cv.docx"))
    app = cv_at(workspace, "cv.docx")
    posted(app, PAYMENTS_PM)
    app.assess_cv(next(iter(app.tracker.jobs(where="company=?", params=("Ipê Pagamentos",))))["uid"])

    warnings = next(line for line in reports.daily(app).read_text(encoding="utf-8").splitlines()
                    if line.startswith("- Recurring ATS/parsing warnings: "))

    assert "No tables or text boxes: 1 table(s), 0 text box(es) ×1" in warnings
    assert not [code for code in ("no_tables_or_text_boxes", "dates_parseable", "single_column") if code in warnings]


def test_a_systems_own_file_limits_can_be_applied_from_outside(app):
    from give_me_jobs.checks import FileLimits
    posted(app, PAYMENTS_PM)
    job = next(iter(app.tracker.jobs(where="company=?", params=("Ipê Pagamentos",))))

    readability = app.checks(job, limits=FileLimits(formats=("docx",), max_mb=0.05, source="DOCX-only system"))[
        "readability"]

    assert readability["limits"] == {"formats": ["docx"], "max_mb": 0.05, "source": "DOCX-only system"}
    assert (_statuses(readability)["file_format"], _statuses(readability)["file_size"]) == ("fail", "fail")


def test_the_tailoring_decision_reads_readability_from_this_check_file_size_included(workspace, sample_jobs):
    oversized_cv(workspace)
    app = cv_at(workspace, "big_cv.pdf")  # parses as cleanly as the master CV, but is over 2.5 MB
    app.ingest(sample_jobs)
    acme = next(iter(app.tracker.jobs(where="company=?", params=("Acme AI",))))
    app.llm = ats_ai(ACME_REQUIREMENTS, met(4, 2))  # 91%: high enough to use the CV as it is, if it reads cleanly
    app.evaluate([acme["uid"]], force=True)

    app.assess_cv(acme["uid"])

    tailoring = ats_of(app.tracker.job(acme["uid"]))["tailoring"]
    assert (tailoring["before"], tailoring["decision"]) == (91, "CUSTOM_CV")
    assert "risks not being read" in tailoring["reasons"][0] and "3.1 MB (limit: 2.5 MB)" in tailoring["reasons"][0]


def test_cv_check_shows_the_readability_check_the_decision_reads(workspace, sample_jobs):
    oversized_cv(workspace)
    app = App(load_settings(workspace))
    app.ingest(sample_jobs)
    app.evaluate()
    uid = next(iter(app.tracker.jobs(where="company=?", params=("Acme AI",))))["uid"]

    master = gmj_in_process("cv", "check", uid[:8]).output.splitlines()
    big = gmj_in_process("cv", "check", uid[:8], "--cv", str(workspace / "profile" / "big_cv.pdf")).output.splitlines()

    # Acme AI's posting is on Greenhouse, so its file limits apply (see test_ats_models.py)
    assert "1) CV readability: low risk of not being scored (master_cv.pdf; Greenhouse: DOC, DOCX, PDF, RTF or TXT up " \
           "to 2.5 MB)" in master
    assert "   + File size: 0.1 MB (limit: 2.5 MB)" in master
    assert "1) CV readability: high risk of not being scored: File size (big_cv.pdf; Greenhouse: DOC, DOCX, PDF, RTF " \
           "or TXT up to 2.5 MB)" in big
    assert "   - File size: 3.1 MB (limit: 2.5 MB)" in big
    assert big[0] == "Decision: Custom CV"
    assert not [code for code in ("PASS", "FAIL", "WARN", "years_experience") if code in "\n".join(master + big)]


def test_the_baseline_cv_check_names_each_parsing_check_in_plain_words(app):
    baseline = gmj_in_process("cv", "check").output

    assert "- OK: One column — single-column reading order" in baseline.splitlines()
    assert not [code for code in ("single_column", "text_extractable", "PASS", "`") if code in baseline]


def test_cv_check_works_out_a_missing_match_on_demand_but_keeps_it_only_for_jobs_past_the_filters(
        workspace, sample_jobs):
    (workspace / "config" / "settings.local.yaml").write_text("scoring:\n  heuristic_prefilter: 65\n", encoding="utf-8")
    app = App(load_settings(workspace))
    app.ingest(sample_jobs)
    app.evaluate()  # DataGmbH's rules-based score of 59 is under this pre-filter: no ATS match
    data_gmbh, paylatam = (next(iter(app.tracker.jobs(where="company=?", params=(c,)))) for c in ("DataGmbH", "PayLatam"))
    app.tracker.update_job(paylatam["uid"], ats_explanation=None)  # past the filters, as a tracker from before it had
    app.tracker.commit()

    under = gmj_in_process("cv", "check", data_gmbh["uid"][:8])
    past = gmj_in_process("cv", "check", paylatam["uid"][:8])

    assert under.exit_code == past.exit_code == 0, under.output + past.output
    assert any(line.startswith("2) ATS match: ") and "Rough estimate (no AI)" in line for line in under.output.splitlines())
    app = App(load_settings(workspace))
    data_gmbh, paylatam = app.tracker.job(data_gmbh["uid"]), app.tracker.job(paylatam["uid"])
    assert (ats_of(data_gmbh), data_gmbh["cv_assessment"]) == (None, None)  # worked out, shown, not kept
    checks = ats_of(paylatam)["checks"]
    assert _item(checks["knockout"], "location")["status"] == "pass"
    assert (checks["title"]["status"], checks["readability"]["status"]) == ("aligned", "low")
    assert paylatam["cv_assessment"] is not None


def test_no_check_changes_the_ats_match_percent(workspace, sample_jobs):
    oversized_cv(workspace)
    app = cv_at(workspace, "big_cv.pdf")  # it reads cleanly, but it is over the size limit of Acme AI's system
    acme = next(j for j in sample_jobs if j.company == "Acme AI")
    acme.description += "\n- Fluent Spanish is required."  # a knockout the example candidate's answer fails
    app.ingest([acme])
    app.llm = ats_ai(ACME_REQUIREMENTS, ACME_RATINGS)
    app.evaluate([acme.uid])

    ats = ats_of(app.tracker.job(acme.uid))

    assert (ats["checks"]["knockout"]["status"], ats["checks"]["readability"]["status"]) == ("fail", "high")
    # the same as without them: 8 of 11 points, up to 9 if the unknown is met (see test_ats_match.py)
    assert (ats["percent"], ats["up_to"], ats["tier"]) == (73, 82, "C")


INTERNAL_CODES = ["work_authorization", "on_site_or_relocation", "licence_or_certification", "minimum_years",
                  "answer_key", "file_format", "file_size", "no_tables_or_text_boxes", "text_extractable", "unchecked",
                  "work_eligibility.", "identity.", ": pass", "UNCLEAR", "pm_start"]


def _checks_section(shown: str) -> list[str]:
    lines = shown.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("  Separate checks"))
    end = next((i for i in range(start + 1, len(lines)) if not lines[i].startswith("    ")), len(lines))
    return lines[start:end]


def test_show_presents_the_three_checks_apart_from_the_percent_in_plain_words(app):
    posted(app, PAYMENTS_PM + "\n- You must be authorized to work in Brazil.")
    job = next(iter(app.tracker.jobs(where="company=?", params=("Ipê Pagamentos",))))

    shown = gmj_in_process("show", job["uid"][:8])

    assert shown.exit_code == 0, shown.output
    years = app.profile.years_pm
    assert _checks_section(shown.output) == [
        "  Separate checks (never averaged into the percent):",
        "    Knockout check: not resolved yet — 2 knockout requirement(s) to resolve",
        "      + Where you live — Eligibility: Location on the posting: Curitiba, Brazil. The posting hires where you live.",
        '      + Language — "Fluent English and Portuguese." The posting requires English; your level meets it. '
        "Your answer: Fluent.",
        '      + Language — "Fluent English and Portuguese." The posting requires Portuguese; your level meets it. '
        "Your answer: Native.",
        '      ? Work authorization — "You must be authorized to work in Brazil." The posting asks for authorization '
        "to work where you live; you haven't answered it yet: answer whether you are authorized to work in Brazil in "
        'your Application answers (profile/application_answers.yaml, under "work_eligibility", '
        '"authorized_to_work_in_brazil") to resolve it.',
        '      ? Minimum years — "4+ years as a Product Manager in fintech, payments or financial infrastructure." The '
        "posting asks for 4+ years; you haven't answered it yet: answer your years of experience in product in your "
        'Application answers (profile/application_answers.yaml, under "identity", "years_pm_experience") to resolve '
        "it.",
        '    Title & seniority: in line with your level — The posting is mid level ("Product Manager, Payments"), one level below '
        f'your most recent title "Senior Product Manager". It asks for 4+ years; you have {years} in product.',
        "    CV readability: low risk of not being scored (master_cv.pdf; general rules: PDF or DOCX up to 2.5 MB)",
        "      + all 13 checks passed"]
    assert not [code for code in INTERNAL_CODES if code in shown.output]


def test_show_lists_each_readability_problem_with_what_passed_counted(workspace):
    (workspace / "profile" / "cv.txt").write_text("Senior Product Manager\n", encoding="utf-8")
    app = cv_at(workspace, "cv.txt")
    posted(app, PAYMENTS_PM)
    job = next(iter(app.tracker.jobs(where="company=?", params=("Ipê Pagamentos",))))

    readability = _checks_section(gmj_in_process("show", job["uid"][:8]).output)[-4:]

    assert readability == [
        "    CV readability: high risk of not being scored: The file opens, Accepted format (cv.txt; general rules: "
        "PDF or DOCX up to 2.5 MB)",
        "      - The file opens: unsupported format .txt; use PDF or DOCX",
        "      - Accepted format: TXT (accepted: PDF, DOCX)",
        "      + 1 other check passed"]


def test_the_daily_report_gives_each_best_job_its_three_checks_on_one_line(app, sample_jobs):
    from give_me_jobs import reports
    app.ingest(sample_jobs)
    app.evaluate()

    report = reports.daily(app).read_text(encoding="utf-8")

    assert "    - Checks: knockout check not resolved yet (answer your years of experience in product) · title & " \
           "seniority in line with your level · CV readability: low risk of not being scored" in report_entry(report, "Acme AI")
    assert "    - Checks: knockout check not resolved yet (answer your years of experience in product; verify where " \
           "the employer hires) · title & seniority in line with your level · CV readability: low risk of not being scored" \
           in report_entry(report, "TimeZoneCo")


def test_the_daily_report_says_in_plain_words_when_the_knockout_check_passes(workspace, sample_jobs):
    from give_me_jobs import reports
    app = answering(workspace, "identity", years_pm_experience=8)
    app.ingest(sample_jobs)
    app.evaluate()

    report = reports.daily(app).read_text(encoding="utf-8")

    assert "    - Checks: knockout check passed · title & seniority in line with your level · CV readability: low risk of not being " \
           "scored" in report_entry(report, "Acme AI")


def test_the_location_check_never_quotes_an_eligibility_code(app):
    posted(app, PAYMENTS_PM)
    job = next(iter(app.tracker.jobs(where="company=?", params=("Ipê Pagamentos",))))
    app.tracker.update_job(job["uid"], eligibility="UNCLEAR", eligibility_evidence="UNCLEAR: ")  # no evidence

    location = _item(app.checks(app.tracker.job(job["uid"]))["knockout"], "location")

    assert (location["status"], location["quote"]) == ("unknown", "")
