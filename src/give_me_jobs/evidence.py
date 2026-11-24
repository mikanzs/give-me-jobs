"""Evidence behind a Fit score: the posting's own words next to the Fact bank bullet that proves them.

An evidence pair is {quote, bullet_id}: the quote is copied verbatim from the posting, the bullet id names a bullet
that exists in the Fact bank. A pair that fails either test is never kept, so it can never be shown.
"""
from __future__ import annotations

import re

from .profile import Profile, Taxonomy, jd_keywords
from .textutil import contains_term, fold

COMPONENT_OF = {"pm": "pm_responsibilities", "technical": "technical_domain", "domain": "technical_domain",
                "ai": "ai_data_software"}  # the taxonomy categories whose terms back a Fit component
PAIRS = 3  # evidence pairs kept per component
GAP_CATEGORIES = {"pm", "ai", "technical", "domain", "tools"}  # the taxonomy categories a Candidate can lack
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_LIST_MARK = "-*•· \t"


def _sentences(posting: str) -> list[str]:
    """The posting's sentences, verbatim, without list markers."""
    out = []
    for line in posting.splitlines():
        out += [s.strip().lstrip(_LIST_MARK).strip() for s in _SENTENCE_END.split(line)]
    return [s for s in out if s]


def verbatim(quote: str, posting: str) -> str | None:
    """The posting's own words for a quote (case and spacing as the posting has them), or None when the posting
    doesn't contain it."""
    words = (quote or "").strip().strip("\"'“”‘’").split()
    if not words:
        return None
    match = re.search(r"\s+".join(map(re.escape, words)), posting or "", re.I)
    return match.group(0) if match else None


def _quote(posting_sentences: list[str], variants: list[str], used: set[str]) -> str | None:
    """The first sentence naming the term, preferring one not quoted yet."""
    naming = [s for s in posting_sentences if any(contains_term(fold(s), v) for v in variants)]
    return next((s for s in naming if s not in used), naming[0] if naming else None)


def term_pairs(jd: str, profile: Profile, tax: Taxonomy) -> dict[str, list[dict]]:
    """Per Fit component: pairs for the posting's taxonomy terms that a Fact bank bullet proves."""
    posting_sentences, out = _sentences(jd), {}
    for term, info in jd_keywords(tax, jd).items():
        component = COMPONENT_OF.get(info["category"])
        if not component:
            continue
        pairs, proof = out.setdefault(component, []), profile.proof(term)
        if not proof or len(pairs) >= PAIRS:
            continue
        quote = _quote(posting_sentences, tax.variants(term), {p["quote"] for p in pairs})
        pair = {"quote": quote, "bullet_id": proof[0]}
        if quote and pair not in pairs:
            pairs.append(pair)
    return {k: v for k, v in out.items() if v}


def gaps(jd: str, profile: Profile, tax: Taxonomy) -> list[dict]:
    """The posting's skill and experience terms no Fact bank bullet proves, required ones first, each {term, kind}:
    unproven when the Fact bank names the term without proof (a skill, an empty equivalents list), not_in_cv when
    it doesn't name it at all. Languages and company traits are left to their own Fit components."""
    terms = [(t, info) for t, info in jd_keywords(tax, jd).items()
             if info["category"] in GAP_CATEGORIES and not profile.proof(t)]
    return [{"term": t, "kind": "unproven" if profile.mentions(t) else "not_in_cv"}
            for t, info in sorted(terms, key=lambda ti: not ti[1]["required"])]
