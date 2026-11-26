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


def checkup(settings: Settings) -> list[Check]:
    """Every item of the checklist, in its order. The slow checks (a browser launch, a call to the AI, the
    scheduler) run at the same time."""
    with ThreadPoolExecutor(max_workers=3) as pool:
        slow = [pool.submit(ai, settings), pool.submit(browser), pool.submit(schedule, settings)]
        return [fact_bank(settings), answers(settings), *(check.result() for check in slow), email(settings)]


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
    """The Application answers file exists and no answer in it is unknown: every answer the Preferences page asks,
    and every other answer the file holds."""
    if not settings.path("answers").exists():
        return Check("answers", "Application answers", True, False, "Application answers",
                     f"missing ({settings.get('paths.answers')}): forms needing them will be queued",
                     {"missing": True, "unanswered": []})
    empty = unanswered(settings)
    return Check("answers", "Application answers", True, not empty,
                 f"Unanswered fields in application_answers.yaml ({len(empty)})", "forms needing them will be queued",
                 {"missing": False, "unanswered": empty})


def unanswered(settings: Settings) -> list[tuple[str, ...]]:
    """Every unknown answer, as the parts of its place in the answers file: each null in the file, then each answer
    the Preferences page asks that the file doesn't hold yet."""
    found: list[tuple[str, ...]] = []

    def walk(node: Any, path: tuple[str, ...]) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                walk(value, (*path, str(key)))
        elif node is None and path:
            found.append(path)

    walk(settings.answers, ())
    for asked in preferences.ANSWERS:
        place = tuple(asked.setting.split(".", 1))
        if asked.kind not in ("licences", "approved") and place not in found and asked.read(settings) is None:
            found.append(place)
    return found


def ai(settings: Settings) -> Check:
    """The AI option answers (for Claude Code: installed, and signed in). Choosing no AI is done too: scoring is then
    rules-based only."""
    llm = LLM(settings)
    configured = llm.available  # installed (Claude Code), or its key or address set
    working, line = llm.check()
    return Check("ai", "AI option", True, working or llm.provider == "none", f"LLM ({llm.provider}/{llm.model})",
                 line, {"provider": llm.provider, "configured": configured})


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
