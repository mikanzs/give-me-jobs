"""The board's Finish setup checklist: the doctor's checks (see `doctor`), in the Candidate's words.

Each item says whether it is done and what that means; one that isn't done says how to fix it and, where the board can
fix it, which Preferences section to open (`section`: a Preferences section's key, or "secrets"). The page hides the
checklist once every required item is done (`done`). Nothing here reads a secret's value: only whether it is set."""
from __future__ import annotations

from .. import doctor, preferences
from ..config import Settings

WITHOUT_AI = "Until it works, Fit scores are rules-based only, and there are no Tailored CVs or Cover letters."
OPTIONS = dict(preferences.AI_OPTIONS)
ASKED = {tuple(f.setting.split(".", 1)): f.label for f in preferences.ANSWERS}  # an answer's place -> its label


def view(settings: Settings) -> dict:
    """The checklist as the page shows it: every item in order, how many required ones are left, and whether setup
    is done (every required item done; an optional one never keeps it showing)."""
    found = doctor.checkup(settings)
    return {"done": doctor.finished(found), "left": sum(1 for c in found if c.required and not c.done),
            "items": [_item(check) for check in found]}


def _item(check: doctor.Check) -> dict:
    says, fix, more = WORDS[check.key](check)
    return {"name": check.name, "required": check.required, "done": check.done, "says": says,
            "fix": None if check.done else fix, **more}


def _fix(how: str, section: str | None = None, link: str | None = None) -> dict:
    """How to fix an item, and the Preferences section to open for it (its link's words), when the board has one."""
    return {"how": how, "section": section, "link": link}


# ---------------------------------------------------------------- each item in the Candidate's words
def _fact_bank(check: doctor.Check):
    if check.done:
        return "Your Fact bank is in place: everything the agent writes for you comes only from it.", None, {}
    return ("You have no Fact bank of your own yet, so the agent can't prepare or apply for you. It never uses the "
            "fictional example candidate's.",
            _fix("Make your Fact bank from your CV, as profile/master_profile.yaml in the give-me-jobs folder (Claude "
                 "Code can make it with you there), then check again."), {})


def _answers(check: doctor.Check):
    fix = _fix("Fill them in under Application answers. The sensitive ones are marked there: only you decide them.",
               "answers", "Application answers in Preferences")
    if check.facts["missing"]:
        return ("You have no Application answers yet, so every form question that needs one waits for you.", fix,
                {"empty": []})
    empty = [_label(place) for place in check.facts["unanswered"]]
    if not empty:
        return "Every Application answer is filled in.", None, {"empty": []}
    count = "1 Application answer is" if len(empty) == 1 else f"{len(empty)} Application answers are"
    return f"{count} empty, so a form that asks one waits for you.", fix, {"empty": empty}


def _label(place: tuple[str, ...]) -> str:
    """An unknown answer as the Candidate reads it: its label on the Preferences page, the question itself for an
    answer to a specific question, or its name in the answers file in plain words."""
    if place in ASKED:
        return ASKED[place]
    if place[0] in ("approved_answers", "licences_and_certifications") and len(place) > 1:
        return place[1]
    return place[-1].replace("_", " ").capitalize()


def _ai(check: doctor.Check):
    provider, option = check.facts["provider"], OPTIONS.get(check.facts["provider"], "The AI option you chose")
    if provider == "none":
        return ("No AI, as you chose: Fit scores are rules-based only, and there are no Tailored CVs or Cover "
                "letters.", None, {})
    if check.done:
        return f"{option}: working.", None, {}
    other = "or choose another AI option."
    if provider == "claude_code" and not check.facts["configured"]:
        says, how = "Claude Code isn't installed on this computer.", f"Install Claude Code and sign in to it, {other}"
    elif provider == "claude_code":
        says = "Claude Code is installed but isn't answering: it isn't signed in, or its usage limit is reached."
        how = f"Sign in to Claude Code (run claude once), or wait for your usage limit to reset, {other}"
    elif provider == "anthropic":
        says, how = "The Anthropic API key isn't set.", f"Put your key in the .env file as ANTHROPIC_API_KEY, {other}"
    elif provider == "openai_compatible":
        says, how = "There's no AI server address.", f"Enter your AI server's address, {other}"
    else:
        says, how = "The AI option you chose isn't one the agent knows.", "Choose an AI option."
    return f"{says} {WITHOUT_AI}", _fix(how, "ai", "AI in Preferences"), {}


def _browser(check: doctor.Check):
    if check.done:
        return "The browser the agent fills in application forms with is installed.", None, {}
    return ("The browser the agent fills in application forms with isn't installed, so it can't apply.",
            _fix("Run setup again: it installs the browser."), {})


def _schedule(check: doctor.Check):
    if check.done:
        return "The schedule is installed on this computer: Runs happen on their own.", None, {}
    return ("The schedule isn't installed for this folder on this computer, so no Run happens on its own.",
            _fix("Run setup again: it installs the schedule. Its days and times are in your Preferences.", "schedule",
                 "Schedule in Preferences"), {})


def _email(check: doctor.Check):
    if check.done:
        return "On: confirmations and Responses are read from your email.", None, {}
    said = ("On, but the email address or its app password isn't set, so no email is read." if check.facts["on"]
            else "Off: Submissions are confirmed only from the application page, and Responses aren't read from your "
                 "email.")
    return (said, _fix("Put the email address and an app password in the .env file as IMAP_USER and IMAP_PASSWORD, "
                       "then turn the email monitor on in config/settings.local.yaml (monitor: email_enabled: true).",
                       "secrets", "Secrets in Preferences"), {})


WORDS = {"fact_bank": _fact_bank, "answers": _answers, "ai": _ai, "browser": _browser, "schedule": _schedule,
         "email": _email}
