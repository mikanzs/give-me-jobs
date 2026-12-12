# 07: Application answers as a real form, counting only answers the agent uses

**What to build:**

**Every answer in the file is used, or said to be unused**
- Six answers that answers files can hold are read by nothing today. Make each one a real Application answer: on the
  Preferences page, and used by form filling when a form asks it:
  - **Pronouns** (About you, optional, not sensitive);
  - **Do you have a CNPJ?** (yes/no), **Are you open to an employer of record (EOR)?** (yes/no), **Are you willing to
    travel?** (yes/no): Work eligibility, sensitive;
  - **Minimum expected compensation** and **Target expected compensation**, with their **currency** (the file's
    `compensation.currency`): Compensation, sensitive.
- Form filling uses them only for a form question that clearly asks for them; a sensitive one is never guessed, and
  empty means the form waits for the Candidate (a Pending question), as for every other sensitive answer. A form asking
  for a salary range or a number uses min/target; one asking in words still uses "Expected compensation".
- `gmj doctor`, the Finish setup line and its "Which ones" list count only answers the agent uses. A key in the file
  that nothing reads is named once by `gmj doctor` as "not used by the agent", never as missing.
- A test fails when form filling reads an answer the Preferences page doesn't offer, or the page offers one nothing
  reads, so the two can't drift apart again.
- Every new answer is optional: none joins the answers most forms ask (setup is never blocked by them).

**The form**
- Groups (About you, Work eligibility, Compensation, Availability, Consents, Licences and certifications, Answers to
  specific questions) each with a clear heading, said once, and a count ("9 of 14 answered").
- "Show only empty" hides answered fields across the section.
- Short fields (city, state, country, time zone, languages, years) sit two to a row on wide screens; one column on
  phones.
- The right control for each kind:
  - language levels: a list (Basic, Intermediate, Advanced, Fluent, Native, Not answered yet); an existing answer
    outside the list is kept and shown;
  - yes/no: three choices, Yes / No / Not answered yet, as a radio group;
  - years: a number field;
  - addresses: checked as web addresses, with a plain message when not.
- Sensitive: one note per group ("Only you decide these. The agent never answers them for you; left empty, a form
  that asks one waits for you.") and a small "Sensitive" tag on each field, instead of the note under every field.
- "Needed by most forms" shows only on an empty answer most forms ask; filled answers carry no such line.
- A Save bar stays in view while the section has unsaved changes ("2 unsaved changes · Save answers"), with the save
  result shown there. Nothing is saved that the Candidate didn't change.
- The Finish setup link to Application answers lands on the first empty answer most forms ask.

Design check (see spec): the whole section, with answers empty, partly and fully filled, "Show only empty" on, the Save
bar with unsaved changes, a validation message; light and dark, 1366 and 390 wide. Fictional answers only.

See spec: Board design (Application answers).

**Blocked by:** 06

**Status:** resolved

- [x] Pronouns, CNPJ, EOR, travel, min/target compensation and currency are on the page and used by form filling
- [x] Sensitive new answers are never guessed; empty, the form waits as a Pending question (tests)
- [x] Doctor and Finish setup count only used answers; unused keys named once by the doctor (tests)
- [x] A test ties the page's answers to the ones form filling reads
- [x] Groups with counts, "Show only empty", the right control per kind, one sensitive note per group
- [x] The Save bar with unsaved changes and its result; the setup link lands on the first needed empty answer
- [x] Design check done

## Comments

- 2026-12-12 (implementer): built on `ticket/board-design-07`.
  - Form filling: Pronouns fills a question asking for pronouns once given (not sensitive); empty, it stays a
    demographic question (optional: skipped; required: "prefer not to say" when offered, else a Pending question).
    "Do you have/hold a CNPJ" reads `has_cnpj`; "employer of record"/"EOR" reads `open_to_eor`; "willing/able/open
    to travel" or "travel required/up to" reads `willing_to_travel`; other contractor/PJ/CNPJ questions still read
    `open_to_contractor_pj`. A salary question asking a number (number field), a range, a minimum or a target reads
    `expected_min`/`expected_target` with `currency`; "Salary currency" reads the currency. All sensitive.
  - Decision: min and target are whole amounts per year. A number or range question is answered only when the
    currency is set and matches any currency the form names, and the form doesn't ask per month/hour/day/week;
    otherwise it waits for the Candidate (never converted or guessed). Range in a text box: "USD 60,000 to 75,000
    per year". Questions in words keep "Expected compensation" (or the reais one).
  - Years of experience in product: a form now gets the Candidate's answer when given, else the CV's dates (so the
    page's answer is used, as the Knockout check already did).
  - Tie test (`test_form_filling_reads_exactly_the_answers_the_preferences_page_offers`): every `_a(ctx, "...")`
    in `apply/fields.py` equals the page's answers, apart from approved answers (every form, by question) and
    licences (the Knockout check); it also fails if a rule reads `ctx.answers` any other way.
  - Doctor/Finish setup: only answers the agent uses count (page answers, entries of approved answers and licences).
    Others are named once by `gmj doctor`: "In your answers file, but not used by the agent (nothing reads them):
    …". Fixed "most forms asks is" → "ask is".
  - Page: kinds `level` (list + "As you wrote it"), `yes_no` as radios, `years`/`amount` number fields (text when
    the file holds words), `web_address` (checked as typed and by the server), `currency` (three-letter code).
    Short fields pair through a subgrid so boxes line up when a label wraps. Save bar: sticky while changed or just
    saved; "Show only empty" is kept for the page's life and hides by saved state.
  - Detector: 0 anti-patterns; the same 3 advisory dialog notes as 06 (justified there).
- Built in fd84691, merged b8b80ef. Full suite 1019 passed.
