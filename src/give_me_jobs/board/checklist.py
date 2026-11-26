"""The board's Finish setup checklist: the doctor's checks (see `doctor`), in the Candidate's words.

Each item says whether it is done and what that means; one that isn't done says how to fix it and, where the board can
fix it, which Preferences section to open (`section`: a Preferences section's key, or "secrets"). The page hides the
checklist once every required item is done (`done`). Nothing here reads a secret's value: only whether it is set."""
from __future__ import annotations

from .. import doctor, preferences
from ..config import Settings

WITHOUT_AI = "Until it works, Fit scores are rules-based only, and there are no Tailored CVs or Cover letters."
OPTIONS = dict(preferences.AI_OPTIONS)


def view(settings: Settings, last: dict[str, doctor.Check]) -> dict:
    """The checklist as opening the board shows it, without calling the AI or starting the browser: those two items
    as "Check again" last found them (`last`, kept for as long as the board runs), or not checked yet."""
    return _shown(doctor.quick(settings, last))


def check(settings: Settings, last: dict[str, doctor.Check]) -> dict:
    """The checklist with every check run now, as "Check again" asks; what the AI and browser checks found is kept
    in `last`."""
    found = doctor.checkup(settings)
    last.update({c.key: c for c in found if c.key in doctor.LIVE})
    return _shown(found)


def _shown(found: list[doctor.Check]) -> dict:
    """The checklist as the page shows it: every item in order, how many required ones are left (and how many of
    them aren't checked yet), and whether setup is done (every required item done; an optional one never keeps it
    showing)."""
    return {"done": doctor.finished(found), "left": sum(1 for c in found if c.required and not c.done),
            "unchecked": sum(1 for c in found if not c.checked), "items": [_item(check) for check in found]}


NOT_CHECKED = {  # an item whose check calls the AI or starts the browser, before "Check again" ran it
    "ai": "{option}: not checked yet since the board started. Check again asks it one short question to see "
          "whether it answers.",
    "browser": "The browser the agent fills in application forms with: not checked yet since the board started. "
               "Check again starts it to see whether it works.",
}


def _item(check: doctor.Check) -> dict:
    if not check.checked:
        says = NOT_CHECKED[check.key].format(option=OPTIONS.get(check.facts.get("provider"), "Your AI option"))
        return {"name": check.name, "required": check.required, "done": False, "checked": False, "says": says,
                "fix": None}
    says, fix, more = WORDS[check.key](check)
    return {"name": check.name, "required": check.required, "done": check.done, "checked": True, "says": says,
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
    """Done once every answer most forms ask is filled in; every other empty answer is listed too, without keeping
    the checklist here (left unknown, a form asking it waits for the Candidate)."""
    fix = _fix("Fill them in under Application answers. The sensitive ones are marked there: only you decide them.",
               "answers", "Application answers in Preferences")
    if check.facts["missing"]:
        return ("You have no Application answers yet, so every form question that needs one waits for you.", fix,
                {"empty": [], "required_empty": []})
    empty = [doctor.label(place) for place in check.facts["unanswered"]]
    required = [doctor.label(place) for place in check.facts["required"]]
    listed = {"empty": empty, "required_empty": required}
    if required:
        count = "1 Application answer" if len(required) == 1 else f"{len(required)} Application answers"
        verb = "asks is" if len(required) == 1 else "ask are"
        return (f"{count} most forms {verb} empty ({', '.join(required)}), so applying waits for you.", fix,
                listed)
    if not empty:
        return "Every Application answer is filled in.", None, listed
    others = "1 other is" if len(empty) == 1 else f"{len(empty)} others are"
    return (f"Every Application answer most forms ask is filled in. {others} empty: a form that asks one waits for "
            f"you.", None, listed)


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
    if check.facts["on"]:
        return ("On, but the email address or its app password isn't set, so no email is read.",
                _fix(f"Put the email address and an app password in the .env file as {SECRETS}, then check again.",
                     "secrets", "Secrets in Preferences"), {})
    return ("Off: Submissions are confirmed only from the application page, and Responses aren't read from your "
            "email.",
            _fix(f"Turn the email monitor on in your Preferences, and put the email address and an app password in "
                 f"the .env file as {SECRETS}.", "email", "Email monitor in Preferences"), {})


SECRETS = " and ".join(doctor.EMAIL_SECRETS)  # the names the Secrets section of the Preferences shows them by


WORDS = {"fact_bank": _fact_bank, "answers": _answers, "ai": _ai, "browser": _browser, "schedule": _schedule,
         "email": _email}
