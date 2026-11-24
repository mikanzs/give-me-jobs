"""Fabrication guard: generated text may only contain numbers, skills and named tools that exist in the fact bank."""
from __future__ import annotations

import re

from ..profile import Profile, Taxonomy
from ..textutil import contains_term, fold

_NUM = re.compile(r"\d+(?:[.,]\d+)?")
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9+#./-]*[A-Za-z0-9+#]|[A-Z]")


def numbers(text: str) -> set[str]:
    return {n.replace(",", ".") for n in _NUM.findall(text)}


def check_text(text: str, source_text: str, profile: Profile, tax: Taxonomy, jd: str = "",
               allowed_extra: set[str] | None = None) -> list[str]:
    """Return violations (empty list = OK).
    1. every number must exist in the rewritten source or the fact bank (years like 2024 are fine)
    2. every taxonomy skill the output mentions must be one the candidate has
    3. capitalised names (tools, products, acronyms) that come from the JD must also exist in the fact bank"""
    violations = []
    allowed_nums = numbers(source_text) | numbers(profile.text) | {str(profile.years_pm)}
    for n in numbers(text):
        if n not in allowed_nums and not re.fullmatch(r"(19|20)\d\d", n):
            violations.append(f"number '{n}' is not in the fact bank")

    out_f = fold(text)
    for cat, canon, variants in tax.terms:
        if cat in ("languages", "company_signals"):
            continue
        if any(contains_term(out_f, v) for v in variants) and not profile.has(canon):
            violations.append(f"claims '{canon}', which is not in the fact bank")

    if jd:
        bank = fold(profile.text + " " + source_text)
        jd_f = fold(jd)
        extra = {fold(x) for x in (allowed_extra or set())}
        for m in _WORD.finditer(text):
            tok = m.group(0)
            before = text[:m.start()].rstrip()
            sentence_start = not before or before[-1] in ".!?:\n*#-•●"
            proper = (tok[0].isupper() and not sentence_start) or sum(c.isupper() for c in tok) >= 2
            ft = fold(tok)
            if proper and len(tok) > 1 and ft not in bank and ft not in extra and contains_term(jd_f, ft):
                violations.append(f"uses '{tok}' from the job posting, which is not in the fact bank")
    return sorted(set(violations))
