"""The doctor's checks: what `gmj doctor` reports about this machine and workspace, and the Finish setup checklist the
Job board shows. Both come from `checkup`, so they never disagree.

Each check is one item of the checklist, in this order: the Fact bank, the Application answers, the AI option, browser
automation, the schedule, and the email monitor (optional). An item is done when its check passes; setup is finished
once every required item is done. Every check only reads: nothing is installed or changed."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from . import preferences, scheduler
from .config import Settings
from .llm import LLM

EMAIL_SECRETS = ("IMAP_USER", "IMAP_PASSWORD")  # what the email monitor signs in with, from the environment file


@dataclass(frozen=True)
class Check:
    """One item of the Finish setup checklist, as its check found it."""
    key: str  # which item: fact_bank | answers | ai | browser | schedule | email
    name: str  # the item as the Candidate reads it, on the board and in the doctor's summary
    required: bool  # an optional item never keeps setup from being finished
    done: bool
    label: str  # the doctor's line for it: its label,
    line: str  # and what follows the label
    facts: dict[str, Any] = field(default_factory=dict)  # what the board words the item from
    checked: bool = True  # False: not checked yet (a check that calls the AI or starts the browser, not run)


LIVE = ("ai", "browser")  # the checks that call the AI or start the browser: they run only when asked


def checkup(settings: Settings) -> list[Check]:
    """Every item of the checklist, in its order, each checked now. The slow checks (a browser launch, a call to the
    AI, the scheduler) run at the same time."""
    with ThreadPoolExecutor(max_workers=3) as pool:
        slow = [pool.submit(ai, settings), pool.submit(browser), pool.submit(schedule, settings)]
        return [fact_bank(settings), answers(settings), *(check.result() for check in slow), email(settings)]


def quick(settings: Settings, last: dict[str, Check]) -> list[Check]:
    """Every item of the checklist without calling the AI or starting the browser: those two as `last` found them
    (the last full checkup's, by item), or not checked yet. An AI option that can't work at all (Claude Code not
    installed, no key, no address) is known without calling it."""
    known = last.get("ai")
    now = ai(settings, call=False)
    if not now.checked and known is not None and known.facts["provider"] == now.facts["provider"]:
        now = known
    return [fact_bank(settings), answers(settings), now, last.get("browser") or BROWSER_NOT_CHECKED,
            schedule(settings), email(settings)]


def finished(found: list[Check]) -> bool:
    """Setup is finished: every required item is done."""
    return all(check.done for check in found if check.required)


def summary(found: list[Check]) -> str:
    """The doctor's Finish setup line: what is left, as the Job board's checklist shows it."""
    left = [check.name for check in found if check.required and not check.done]
    optional = [check.name for check in found if not check.required and not check.done]
    said = f"to do: {', '.join(left)}" if left else "done"
    return said + (f" (optional, not set up: {', '.join(optional)})" if optional else "")


# ---------------------------------------------------------------- the checks, one per item
def fact_bank(settings: Settings) -> Check:
    """The Candidate's own Fact bank is in place (never the fictional example candidate's)."""
    why = settings.onboarding_needed
    return Check("fact_bank", "Fact bank", True, why is None, "Fact bank",
                 why or f"ok ({settings.get('paths.master_profile')})")


def answers(settings: Settings) -> Check:
    """The Application answers file exists and no answer most forms ask is unknown (see
    preferences.REQUIRED_ANSWERS). Every other unknown answer is listed too, but never keeps setup from being
    finished: a form asking it waits for the Candidate."""
    if not settings.path("answers").exists():
        return Check("answers", "Application answers", True, False, "Application answers",
                     f"missing ({settings.get('paths.answers')}): forms needing them will be queued",
                     {"missing": True, "unanswered": [], "required": []})
    empty = unanswered(settings)
    required = [place for place in empty if place in REQUIRED]
    if required:
        line = (f"{len(required)} that most forms ask unknown, {len(empty) - len(required)} others: forms needing "
                f"them will be queued")
    else:
        line = f"ok, {len(empty)} others unknown: forms needing them will be queued" if empty else "ok"
    return Check("answers", "Application answers", True, not required, "Application answers", line,
                 {"missing": False, "unanswered": empty, "required": required})


REQUIRED = {tuple(f.setting.split(".", 1)) for f in preferences.ANSWERS if f.required}  # their places in the file
ASKED = {tuple(f.setting.split(".", 1)): f.label for f in preferences.ANSWERS}  # an answer's place -> its label


def label(place: tuple[str, ...]) -> str:
    """An unknown answer as the Candidate reads it: its label on the Preferences page, the question itself for an
    answer to a specific question, or its name in the answers file in plain words."""
    if place in ASKED:
        return ASKED[place]
    if place[0] in ("approved_answers", "licences_and_certifications") and len(place) > 1:
        return place[1]
    return place[-1].replace("_", " ").capitalize()


LISTS = ("approved_answers", "licences_and_certifications")  # parts of the file used whatever their entries are


def used(place: tuple[str, ...]) -> bool:
    """Whether the agent reads the answer at this place in the answers file: one the Preferences page asks (form
    filling reads exactly those, see the test tying the two), or an entry of a list it reads whole."""
    return place in ASKED or place[0] in LISTS


def _places(settings: Settings) -> list[tuple[tuple[str, ...], Any]]:
    """Every answer in the answers file, with its value, by the parts of its place in the file."""
    found: list[tuple[tuple[str, ...], Any]] = []

    def walk(node: Any, path: tuple[str, ...]) -> None:
        if isinstance(node, dict) and (node or not path):
            for key, value in node.items():
                walk(value, (*path, str(key)))
        elif path:
            found.append((path, node))

    walk(settings.answers, ())
    return found


def unused(settings: Settings) -> list[tuple[str, ...]]:
    """Every answer in the answers file the agent never reads (written by hand, or kept from an older file): never
    missing, whatever it holds."""
    return [place for place, _ in _places(settings) if not used(place)]


def unanswered(settings: Settings) -> list[tuple[str, ...]]:
    """Every unknown answer the agent uses, as the parts of its place in the answers file: each null in the file,
    then each answer the Preferences page asks that the file doesn't hold yet; but for one that forms take from the
    CV, which holds it (preferences.FROM_THE_CV)."""
    found = [place for place, value in _places(settings) if value is None and used(place)]
    for asked in preferences.ANSWERS:
        place = tuple(asked.setting.split(".", 1))
        if asked.kind not in ("licences", "approved") and place not in found and asked.read(settings) is None:
            found.append(place)
    on_the_cv = (settings.profile or {}).get("contact") or {}
    return [place for place in found if not on_the_cv.get(preferences.FROM_THE_CV.get(".".join(place), ""))]


def ai(settings: Settings, call: bool = True) -> Check:
    """The AI option answers (for Claude Code: installed, and signed in). Choosing no AI is done too: scoring is then
    rules-based only. Without `call`, an AI option that could work isn't asked: it is not checked yet."""
    llm = LLM(settings)
    configured = llm.available  # installed (Claude Code), or its key or address set
    facts = {"provider": llm.provider, "configured": configured}
    label = f"LLM ({llm.provider}/{llm.model})"
    if not call and configured and not llm.option.without_ai:
        return Check("ai", "AI option", True, False, label, "not checked yet", facts, checked=False)
    working, line = llm.check()
    return Check("ai", "AI option", True, working or llm.option.without_ai, label, line, facts)


BROWSER_NOT_CHECKED = Check("browser", "Browser automation", True, False, "Browser automation", "not checked yet",
                            checked=False)


def browser() -> Check:
    """The browser the agent fills in forms with starts."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        done, line = True, "ok"
    except Exception as e:
        done, line = False, f"missing ({type(e).__name__}) → run setup again (or: uv run playwright install chromium)"
    return Check("browser", "Browser automation", True, done, "Browser automation", line)


def schedule(settings: Settings) -> Check:
    """The schedule is installed, for this folder."""
    try:
        done, line = scheduler.check(settings)
    except Exception as e:  # the doctor reports; it never stops on a check
        done, line = False, f"could not check ({type(e).__name__}: {e})"
    return Check("schedule", "Schedule", True, done, "Schedule", line)


def email(settings: Settings) -> Check:
    """Optional: the email monitor is on, with the address and app password it signs in with."""
    on = bool(settings.get("monitor.email_enabled"))
    missing = [name for name in EMAIL_SECRETS if not os.environ.get(name)]
    line = "off" if not on else f"on, but {' and '.join(missing)} missing in .env: no email is read" if missing else "on"
    return Check("email", "Email monitor", False, on and not missing, "Email monitor", line, {"on": on})
