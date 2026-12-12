"""Where the employer hires, as the board shows it (card-glance 04): a Job's location tags, and its Eligibility
evidence in plain words, both read from the stored posting by the rules (no AI, nothing new stored)."""
from __future__ import annotations

import functools

from .. import wording
from ..filters import eligibility
from ..filters.location_tags import tags as location_tags


def tags(row) -> list[str]:
    """The Job's location tags, in the board's order (a card's and a Latest search row's chips)."""
    return list(_tag_names(row["location"], row["workplace"], row["description"], row["eligibility"]))


@functools.lru_cache(maxsize=8192)
def _tag_names(location, workplace, description, checked) -> tuple[str, ...]:
    """The tags read from this posting, remembered by its text: reading a posting's description takes milliseconds,
    and the board shows every tracked Job (thousands, most behind the toggle) on each refresh. A changed posting or
    verdict is a different key, so a remembered answer is never out of date."""
    row = {"location": location, "workplace": workplace, "description": description, "eligibility": checked}
    return tuple(t.name for t in _tags(row, None))


def shown(row) -> dict:
    """The Eligibility evidence and each location tag with the posting's own words behind it (the card detail), the
    posting read by the rules once for both. Words already quoted as Eligibility evidence are quoted once: a tag
    resting on them points to that quote by its place in the evidence (board-design 06)."""
    now = eligibility.check(row["location"], row["workplace"], row["description"])
    evidence = wording.eligibility_said(row, now)
    return {"evidence": evidence,
            "tags": [{"tag": t.name, "quoted": evidence.index(t.evidence)} if t.evidence in evidence
                     else {"tag": t.name, "evidence": t.evidence} for t in _tags(row, now)]}


def _tags(row, now: eligibility.Eligibility | None) -> list:
    """The Job's location tags. A Job not checked yet is read with the Eligibility the rules give it (`now`, when
    already worked out), so a Job open only to the US never shows Remote: US."""
    posting = (row["location"], row["workplace"], row["description"])
    verdict = row["eligibility"] or (now or eligibility.check(*posting)).status
    return location_tags(*posting, verdict)
