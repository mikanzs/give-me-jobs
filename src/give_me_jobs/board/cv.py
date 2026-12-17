"""Your CV on the board (spec cv-import): upload a CV, follow its read, and see the draft it gives.

The read runs in the board, on a thread of its own: the board answers at once, and the page asks again while it reads.
The CV and its draft stay in the Candidate's profile folder (git-ignored, ADR-0001); nothing about them is logged."""
from __future__ import annotations

import base64
import binascii
import threading

from ..cv import importer
from ..llm import LLM
from . import model


def view(server) -> dict:
    """The pending import as the page shows it."""
    reading = server.cv_reading is not None and server.cv_reading.is_alive()
    return {"cv": importer.status(server.settings, reading)}


def upload(server, body: dict) -> tuple[int, dict]:
    """A CV chosen on the page ({name, data: base64}): kept and read in the background, or refused with the
    reason."""
    try:
        data = base64.b64decode(str(body.get("data") or ""), validate=True)
    except (binascii.Error, ValueError):
        return 400, {"error": model.UNREADABLE}
    settings = server.reload()
    ai = server.ai if server.ai is not None else LLM(settings)
    try:
        importer.accept(settings, str(body.get("name") or ""), data, ai, replace=body.get("replace") is True)
    except importer.AskFirst as ask:  # the page asks the Candidate, then sends it again with replace
        return 409, {"error": str(ask), "confirm": str(ask)}
    except importer.Refused as refused:
        return 400, {"error": str(refused)}
    server.cv_reading = threading.Thread(target=importer.read, args=(settings, ai), daemon=True)
    server.cv_reading.start()
    return 202, view(server)


def decide(server, change: str) -> tuple[int, dict]:
    """The Candidate's decision on the draft they looked over: "use" makes it current, "discard" drops it."""
    settings = server.reload()
    try:
        importer.use(settings) if change == "use" else importer.discard(settings)
    except importer.Refused as refused:
        return 409, {"error": str(refused)}
    server.reload()  # the master CV, the Fact bank, or their paths in the Preferences, may have changed
    return 200, view(server)
