"""Title filter: Product Management / Product Building only (not project mgmt, PO-ops, marketing, design, BA)."""
from __future__ import annotations

import re

from .. import records
from ..textutil import fold

HARD_EXCLUDE = [  # excluded even if "product manager" also appears
    r"\bproject manager\b", r"\bprogram(?:me)? manager\b", r"\bscrum master\b", r"\bagile coach\b",
    r"\bproduct operations?\b", r"\bproduct ops\b", r"\bproduct marketing\b", r"\bproduct designer\b",
    r"\bintern(?:ship)?\b", r"\bestagi", r"\bvice president\b", r"\bvp\b", r"\bchief\b", r"\bcpo\b",
]
SOFT_EXCLUDE = [  # excluded unless the title is clearly a PM/Product Builder title
    r"\bbusiness analyst\b", r"\bproduct design\b", r"\bproduct analyst\b", r"\bproduct support\b",
    r"\bproduct specialist\b", r"\bproduct engineer\b", r"\bsales\b", r"\baccount (?:manager|executive)\b",
    r"\bengineering manager\b", r"\bproduct counsel\b", r"\bcustomer success\b", r"\bsolutions? (?:engineer|architect)\b",
]
PRIMARY = [
    r"\b(?:senior |sr\.? )?(?:technical |ai |ai/ml |ml |genai |platform )?product manager\b",
    r"\bproduct builder\b", r"\b(?:ai )?product lead\b", r"\blead product manager\b",
    r"\bgerente de produtos?\b", r"\bgerente de producto\b", r"\bproduct manager s[eê]nior\b", r"\bpm s[eê]nior\b",
]
SECONDARY = [
    r"\bstaff product manager\b", r"\bprincipal product manager\b", r"\bgroup product manager\b",
    r"\bproduct owner\b", r"\bhead of product\b", r"\bdirector,? product\b|\bproduct director\b",
    r"\bproduct (?:growth|strategy|innovation) manager\b", r"\bproduct development lead\b",
    r"\bassociate product manager\b", r"\bproduct management\b",
]


def classify_title(title: str) -> tuple[str, str]:
    """Return (tier, reason): tier in primary | secondary | excluded | none."""
    t = fold(title).replace("–", "-")
    is_pm = bool(re.search(r"\bproduct manager\b|\bproduct builder\b|\bproduct lead\b|\bgerente de produto", t))
    for p in HARD_EXCLUDE + ([] if is_pm else SOFT_EXCLUDE):
        m = re.search(p, t)
        if m:
            return "excluded", records.TITLE_EXCLUDED.write(words=m.group(0))
    for p in SECONDARY:  # check first: 'staff product manager' also matches the primary regex
        if re.search(p, t):
            return "secondary", "secondary/adjacent title"
    for p in PRIMARY:
        if re.search(p, t):
            return "primary", "primary target title"
    return "none", "not a product management title"


def title_seniority(title: str) -> str:
    t = fold(title)
    if re.search(r"\b(head|director|vp|vice president)\b", t):
        return "head"
    if re.search(r"\b(staff|principal|group)\b", t):
        return "staff"
    if re.search(r"\blead\b", t):
        return "lead"
    if re.search(r"\b(senior|sr\.?|s[eê]nior|iii)\b", t):
        return "senior"
    if re.search(r"\b(associate|junior|jr\.?|apm|entry)\b", t):
        return "associate"
    return "mid"
