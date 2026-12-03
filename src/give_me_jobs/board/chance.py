"""A score's chance as the board colors it: high, medium or low (card-glance 02). It comes from the score's existing
meaning only, with no new thresholds: the Fit score's band, and the ATS match's tier. An ATS match without a tier (a
rough estimate) has no chance and stays neutral. The page maps each chance to a color; the word and the tier stay in
the text, so color is never the only signal."""
from __future__ import annotations

FIT = {"excellent": "high", "strong": "high", "possible": "medium", "low": "low"}  # a Fit score's band -> its chance
ATS = {"A": "high", "B": "high", "C": "medium", "D": "low"}  # an ATS match's tier -> its chance


def of_fit(band: str) -> str:
    """The chance of a Fit score with this band."""
    return FIT[band]


def of_ats(tier: str | None) -> str | None:
    """The chance of an ATS match with this tier; None without a tier."""
    return ATS.get(tier) if tier else None
