"""Where the employer hires, as the board shows it (card-glance 04): a Job's location tags, and its Eligibility
evidence in plain words, both read from the stored posting by the rules (no AI, nothing new stored)."""
from __future__ import annotations

from .. import records
from ..filters import eligibility
from ..filters.location_tags import tags as location_tags


def tags(row) -> list[str]:
    """The Job's location tags, in the board's order (a card's and a Latest search row's chips)."""
    return [t["tag"] for t in tags_with_evidence(row)]


def tags_with_evidence(row) -> list[dict]:
    """Each location tag with the posting's own words behind it (the card detail). A Job not checked yet is read with
    the Eligibility the rules give it, so a Job open only to the US never shows Remote: US."""
    posting = (row["location"], row["workplace"], row["description"])
    verdict = row["eligibility"] or eligibility.check(*posting).status
    return [{"tag": t.name, "evidence": t.evidence} for t in location_tags(*posting, verdict)]


def evidence(row) -> list[str]:
    """The Eligibility evidence the board shows. When the rules still reach the stored verdict, their words now (plain,
    quoting the posting as written), so evidence stored in older words reads the same; otherwise (a verdict the AI
    gave) the words stored with it."""
    code = row["eligibility"]
    if not code:
        return []
    now = eligibility.check(row["location"], row["workplace"], row["description"])
    if now.status == code:
        return now.evidence + now.notes
    return records.eligibility_evidence(code, row["eligibility_evidence"])
