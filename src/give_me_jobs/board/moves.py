"""Updates by dragging: what moving a card from one column to another records, and why the moves that would put the
record into an impossible state are refused. Every move calls the Candidate's own updates (`actions.Actions`), the
same operations as `gmj status`, so the board, the CLI and the reports never disagree."""
from __future__ import annotations

from .. import wording
from ..actions import Actions, Refused, way_back
from ..db import Tracker
from . import model

NAMES = {key: name for key, name, _ in model.COLUMNS}
TARGETS = {**NAMES, model.HIDDEN: "Low fit"}  # where a move can go: a stage, or back behind the toggle (Low fit only)
RESPONSES = {"in_review": "In Review", "assessment": "Assessment", "interview": "Interview",
             "information_requested": "Info Requested"}  # the Response a card moved into In process records
ENDINGS = {"rejected": "Rejected", "withdrawn": "Withdrawn"}  # how a sent Application moved into Closed ended
OFFER_ENDINGS = {**ENDINGS, "accepted": "Offer Accepted", "declined": "Offer Declined"}  # ...and one from Offer
YOURS = {"review": "review", "needs_you": "manual"}  # a stage the Candidate can put a Job in -> the Job's stage
CAN_PLACE = {"review": {"qualified", model.HIDDEN}, "needs_you": {"qualified", "review", "ready", model.HIDDEN}}
NO_EVIDENCE = ("Say what confirms the submission: an application id, a confirmation email, or that you applied "
               "yourself on their site.")
AGENT_MANAGED = {  # the columns only the agent moves cards into, and why
    "qualified": "The agent puts a Job in Qualified from its Fit score and Eligibility: a card can't be moved there.",
    "review": "The agent puts a Job in the Review queue when it needs your judgement first: a card can't be moved "
              "there.",
    "ready": "A Job becomes Ready once the agent has prepared its application materials and you've approved any "
             "Cover letter: a card can't be moved there.",
    "needs_you": "The agent puts a Job in Needs you when it is waiting on you: a card can't be moved there.",
    "unconfirmed": "Only a submission the agent sent without seeing it confirmed is Unconfirmed: a card can't be "
                   "moved there.",
}


class NeedsDetail(Refused):
    """A move that is allowed, but needs one more thing from the Candidate first: `field` names it, and `choices`
    (key -> words) lists the answers to pick from (None: it is typed)."""

    def __init__(self, field: str, reason: str, choices: dict[str, str] | None = None):
        super().__init__(reason)
        self.field, self.choices = field, choices


def request(settings, body: dict) -> tuple[int, dict]:
    """The board's answer to a card the page moved: {"card", "to", and the detail the move needs, if any}; or
    {"card", "undo": true}, the notice's Undo; or {"card", "apply_yourself": true}, the "I'll apply myself" button.
    The HTTP status and what the page reads (the column the card is in now, or why the move was refused)."""
    tracker = Tracker(settings.data_dir / "tracker.db")
    try:
        actions = Actions(settings, tracker)
        before = model.card(tracker, body.get("card"))
        column = move(tracker, actions, body.get("card"), body.get("to"), body)
        way = None if _puts_back(before, body) else back(model.card(tracker, body.get("card")))
        return 200, {"column": column, **({"back": way} if way else {})}  # an undoable move says how: Undo
    except NeedsDetail as needs:
        asked = {"choices": [{"key": k, "label": v} for k, v in needs.choices.items()]} if needs.choices else {}
        return 409, {"error": str(needs), "needs": needs.field, **asked}
    except Refused as refused:
        return 409, {"error": str(refused)}
    finally:
        tracker.close()


def _puts_back(row, body: dict) -> bool:
    """Whether this request put the Job back where it was (Undo, or a reopen from Closed): that has no Undo itself."""
    return body.get("undo") is True or (row is not None and row["stage"] == "closed" and body.get("to") == back(row))


def can_apply_yourself(row, where: str) -> bool:
    """Whether a row can take "I'll apply myself" (board-moves 07): a Job already waiting in Needs you (Blocked, or its
    Cover letter a draft) that isn't Manual, so it can't be dragged there."""
    return where == "needs_you" and row["stage"] != "manual"


def _choice(field: str, given, choices: dict[str, str], reason: str) -> str:
    if not isinstance(given, str) or given not in choices:
        raise NeedsDetail(field, reason, choices)
    return given


def back(row) -> str | None:
    """Where putting the Job back would move it on the board (a column key, or HIDDEN for Low fit): where it was
    before the Candidate moved or closed it; None when there is no way back."""
    stage = way_back(row)
    return model.column({**dict(row), "stage": stage}, None) if stage else None


def _allowed(row, where: str, to) -> None:
    """Refuses a move the Candidate can't make, saying why. They can:
    - move a Job they closed back where it was (one they moved goes back only through Undo, see `move`);
    - put a Qualified or Low fit Job in Review, and any Job before submitting in Manual (Needs you);
    - move a Job before submitting (Low fit included) into Closed, as not interested;
    - move an Unconfirmed or a Manual one into Submitted;
    - move a sent one among Submitted, In process, Offer and Closed."""
    if not isinstance(to, str) or to not in TARGETS:
        raise Refused("The board has no such column. Reload the board and try again.")
    if to == where:
        raise Refused(f"It is already in {TARGETS[to]}.")
    if row["stage"] == "closed" and to == back(row):
        return  # reopened where it was before the Candidate closed it (or a Run closed it as Expired)
    if to == model.HIDDEN:
        raise Refused("Only Undo puts a Job back in Low fit, right after you moved it out.")
    if where == model.HIDDEN:
        if row["stage"] != "low_fit":
            raise Refused("Filtered-out and not yet scored Jobs are never applied to: their rows can't be moved.")
        if to in ("review", "needs_you", "closed"):
            return
        raise Refused("A Low fit Job can go to Review, to Needs you to apply yourself, or to Closed.")
    if to in YOURS and where in CAN_PLACE[to]:
        return
    if to in AGENT_MANAGED:
        raise Refused(AGENT_MANAGED[to])
    if where in model.BEFORE:
        if to == "submitted" and row["stage"] != "manual":
            raise Refused("Only a Job you apply to yourself on the employer's site (Manual), or an Application that "
                          "is Unconfirmed, can be moved into Submitted.")
        if to in ("in_process", "offer"):
            raise Refused("This Job hasn't been submitted: a Response or an Offer comes only once its Application "
                          "is Submitted.")
    elif where == "unconfirmed" and to != "submitted":
        raise Refused("This Application is Unconfirmed: move it into Submitted first, saying what confirms the "
                      "submission.")
    elif row["stage"] != "applied":  # Closed before it was ever sent: taken down, or not interested
        raise Refused("This Job was closed without an Application: there is nothing sent to update.")


def where_to(row, where: str) -> tuple[list[str], str | None]:
    """The stages a row in `where` can be moved to, in the board's order, and when there are none, why it can't move:
    worked out from the same rules that refuse a move, so the page never offers one the board would refuse."""
    stages, why = [], None
    for to in TARGETS:
        if to == where:
            continue
        try:
            _allowed(row, where, to)
        except Refused as refused:
            if to not in AGENT_MANAGED and why is None:
                why = str(refused)  # the row's own reason, not a stage's
            continue
        stages.append(to)
    return stages, (None if stages else why)


def move(tracker, actions: Actions, key, to, details: dict) -> str:
    """Moves the Job whose card key is `key` to the column `to`, recording what the move means. Returns the name of
    the column the Job is in now. Raises Refused (NeedsDetail, when the move only lacks a detail) with a plain
    reason, having changed nothing."""
    row = model.card(tracker, key)
    if row is None:
        raise Refused(model.GONE)
    uid = row["uid"]
    where = model.column(row, tracker.application(uid))
    if details.get("undo") is True:  # the notice's Undo: back where it was, whatever the stages allow
        if back(row) is None:
            raise Refused("There's nothing to undo: this Job is where the agent put it.")
        actions.put_back(uid)
        return TARGETS[model.column(tracker.job(uid), tracker.application(uid))]
    if details.get("apply_yourself") is True:  # board-moves 07
        if not can_apply_yourself(row, where):
            raise Refused("Only a Job waiting in Needs you can be yours to apply to with this button: move it to "
                          "Needs you instead.")
        actions.place(uid, "manual")
        return TARGETS[model.column(tracker.job(uid), tracker.application(uid))]
    _allowed(row, where, to)
    if row["stage"] == "closed" and to == back(row):
        actions.put_back(uid)
    elif to in YOURS and where in CAN_PLACE[to]:
        actions.place(uid, YOURS[to])
    elif where in model.BEFORE | {model.HIDDEN} and to == "closed":
        _choice("ended", details.get("ended"), {"not_interested": "Not interested"},
                "Closing it here means you're not interested: it will never be applied to.")
        actions.dismiss(uid)
    elif to == "submitted":
        evidence = details.get("evidence")
        if not isinstance(evidence, str) or not evidence.strip():
            raise NeedsDetail("evidence", NO_EVIDENCE)
        actions.confirm_submission(uid, evidence)
    elif to == "in_process":
        response = _choice("response", details.get("response"),
                           {k: wording.status(s) for k, s in RESPONSES.items()},
                           "Say which Response it is: in review, assessment, interview, or information requested.")
        actions.record_status(uid, RESPONSES[response])
    elif to == "offer":
        actions.record_status(uid, "Offer")
    elif to == "closed":
        endings = OFFER_ENDINGS if where == "offer" else ENDINGS
        ended = _choice("ended", details.get("ended"), {k: wording.status(s) for k, s in endings.items()},
                        "Say how it ended: rejected, or withdrawn by you." if where != "offer" else
                        "Say how it ended: accepted or declined by you, rejected, or withdrawn by you.")
        actions.record_status(uid, endings[ended])
    return TARGETS[model.column(tracker.job(uid), tracker.application(uid))]
