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

**Status:** ready-for-agent

- [ ] Pronouns, CNPJ, EOR, travel, min/target compensation and currency are on the page and used by form filling
- [ ] Sensitive new answers are never guessed; empty, the form waits as a Pending question (tests)
- [ ] Doctor and Finish setup count only used answers; unused keys named once by the doctor (tests)
- [ ] A test ties the page's answers to the ones form filling reads
- [ ] Groups with counts, "Show only empty", the right control per kind, one sensitive note per group
- [ ] The Save bar with unsaved changes and its result; the setup link lands on the first needed empty answer
- [ ] Design check done
