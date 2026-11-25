"""Cover letter approval from the card (job-board 08): approve the draft, have it rewritten (with the Candidate's
guidance, through the same fabrication guard) or drop it while the form doesn't require one. These are the same
operations the CLI's `gmj cover-letter` commands make (see cover_letter.Letters)."""
from __future__ import annotations

from ..actions import Refused
from ..pipeline import App
from . import detail

DONE = {"approve": "Saved: you approved it.", "rewrite": "Rewritten: read the new letter, then approve it.",
        "drop": "Saved: you dropped it."}  # what the page says once done, under where the letter now stands
UNREADABLE = "The board couldn't read this change. Reload the board and try again."
GONE = "This Job isn't on the board any more. Reload the board."


def change(server, change: str, body) -> tuple[int, dict]:
    """One change to a card's Cover letter, as the page sends it ({"card": <key>, "guidance": <text>}); the HTTP
    status and what the page is told: what was done and the card's detail as it now is, or why it was refused."""
    if not isinstance(body, dict) or not isinstance(body.get("card"), str) or not isinstance(
            body.get("guidance", ""), str):
        return 400, {"error": UNREADABLE}
    agent = App(server.settings)  # the agent, as the CLI starts it: the same operations on the same tracker
    if server.ai is not None:
        agent.llm = server.ai
    try:
        row = detail.job(agent.tracker, body["card"])
        if row is None:
            return 404, {"error": GONE}
        try:
            getattr(agent.letters, change)(row["uid"], *([body.get("guidance", "")] if change == "rewrite" else []))
        except Refused as refused:
            return 409, {"error": str(refused)}
        row = agent.tracker.job(row["uid"])
        return 200, {"done": DONE[change], "detail": detail.detail(agent.tracker, server.settings, row, server.clock())}
    finally:
        agent.tracker.conn.close()
