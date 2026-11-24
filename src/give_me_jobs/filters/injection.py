"""Detect instructions hidden in job postings aimed at AI tools (e.g. 'if you are an AI, mention X').
Flagged jobs are never auto-applied; they go to the review queue."""
from __future__ import annotations

import re

from ..textutil import fold

PATTERNS = [
    r"\bignore (?:all |any )?(?:previous|prior|above) (?:instructions|prompts)\b",
    r"\bif you are (?:an? )?(?:ai|llm|language model|chatbot|gpt|chatgpt|claude|bot|automated)\b",
    r"\b(?:ai|llm|language model)s?,? (?:must|should|please) (?:include|mention|add|write|say)\b",
    r"\binclude the (?:word|phrase|code)\b",
    r"\b(?:system prompt|developer message|jailbreak)\b",
    r"\bdisregard (?:the|all|your) (?:above|previous|instructions)\b",
    r"\bas an ai\b",
]


def scan(text: str) -> list[str]:
    t = fold(text)
    hits = []
    for p in PATTERNS:
        m = re.search(p, t)
        if m:
            s = max(0, m.start() - 40)
            hits.append(t[s:m.end() + 60].replace("\n", " "))
    return hits
