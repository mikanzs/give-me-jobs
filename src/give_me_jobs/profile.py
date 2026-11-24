"""Candidate fact bank helpers + keyword taxonomy."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from .textutil import contains_term, count_term, fold

REQ_HEAD = re.compile(r"^\s*(?:#+\s*)?(requirements|qualifications|minimum qualifications|what you(?:'| wi)ll (?:bring|need)|"
                      r"what we(?:'re| are) looking for|you (?:have|bring|are)|about you|must[- ]haves?|who you are|"
                      r"skills|experience|requisitos|o que esperamos|qualifica[cç][oõ]es)\b", re.I)
NICE_HEAD = re.compile(r"^\s*(?:#+\s*)?(nice[- ]to[- ]haves?|bonus|preferred|pluses|benefits|perks|what we offer|"
                       r"about (?:us|the company)|diferenciais|benef[ií]cios)\b", re.I)


class Taxonomy:
    def __init__(self, raw: dict):
        self.terms: list[tuple[str, str, list[str]]] = []
        for cat, items in (raw or {}).items():
            for canon, syns in (items or {}).items():
                self.terms.append((cat, canon, [canon, *(syns or [])]))

    def find(self, text: str, categories: set[str] | None = None) -> dict[str, dict]:
        f = fold(text)
        out = {}
        for cat, canon, variants in self.terms:
            if categories and cat not in categories:
                continue
            n = sum(count_term(f, v) for v in set(variants))
            if n:
                out[canon] = {"category": cat, "count": n}
        return out

    def variants(self, canonical: str) -> list[str]:
        """A term's spellings: the canonical one and its synonyms."""
        return next((variants for _, canon, variants in self.terms if canon == canonical), [canonical])

    def canonical(self, term: str) -> str | None:
        """The taxonomy's name for a term spelled as its name or one of its synonyms (in any case or accents), or None
        when the taxonomy doesn't know that spelling."""
        f = fold(term).strip()
        return next((canon for _, canon, variants in self.terms if f in {fold(v) for v in variants}), None)


def split_requirements(jd: str) -> tuple[str, str]:
    """Return (requirements_text, nice_to_have_text) using heading heuristics."""
    req, nice, mode = [], [], None
    for line in jd.splitlines():
        if len(line) < 70 and REQ_HEAD.search(line):
            mode = "req"
            continue
        if len(line) < 70 and NICE_HEAD.search(line):
            mode = "nice"
            continue
        if mode == "req":
            req.append(line)
        elif mode == "nice":
            nice.append(line)
    return "\n".join(req), "\n".join(nice)


def jd_keywords(tax: Taxonomy, jd: str) -> dict[str, dict]:
    """JD keywords with an importance weight (requirements section counts more)."""
    req, nice = split_requirements(jd)
    found = tax.find(jd)
    req_found, nice_found = tax.find(req), tax.find(nice)
    for k, v in found.items():
        w = 1.0 + min(v["count"], 4) * 0.25
        if k in req_found:
            w += 1.0
        elif k in nice_found:
            w -= 0.4
        v["weight"] = round(max(w, 0.3), 2)
        v["required"] = k in req_found
    return found


def required_years(jd: str) -> int | None:
    f = fold(jd)
    years = []
    for m in re.finditer(r"(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?(?:years?|yrs|anos)", f):
        ctx = f[max(0, m.start() - 80): m.end() + 80]
        if re.search(r"product|pm\b|experience|experiencia", ctx):
            years.append(int(m.group(1)))
    years = [y for y in years if 1 <= y <= 20]
    return max(years) if years else None


def field_references(data: dict) -> dict[str, str]:
    """The entries a rating may cite besides bullets, by reference, with their text: each language
    ("language:English"), education entry ("education:<degree>") and certification ("certification:<name>") of a Fact
    bank, or of a CV made from it (which has the same keys)."""
    refs = {f"language:{name}": f"{name} ({level})" for name, level in (data.get("languages") or {}).items()}
    for e in data.get("education") or []:
        name = e.get("degree") or e.get("institution")
        if name:
            refs[f"education:{name}"] = ", ".join(x for x in (e.get("degree"), e.get("institution")) if x)
    for c in data.get("certifications") or []:
        refs[f"certification:{c['name']}"] = ", ".join(x for x in (c["name"], c.get("issuer")) if x)
    return refs


@dataclass
class Bullet:
    id: str
    company: str
    role_id: str
    title: str
    text: str
    tags: list[str]


class Profile:
    def __init__(self, data: dict, taxonomy: Taxonomy):
        self.data = data
        self.tax = taxonomy
        self.bullets: list[Bullet] = []
        for exp in data.get("experience", []):
            for role in exp.get("roles", []):
                for b in role.get("bullets", []):
                    self.bullets.append(Bullet(b["id"], exp["company"], role["id"], role["title"], b["text"], b.get("tags", [])))
        self.skills = [s for group in (data.get("skills") or {}).values() for s in group]
        self.verified = {k: v for k, v in (data.get("verified_equivalents") or {}).items() if v}
        parts = [*(data.get("summaries") or {}).values(), *[b.text for b in self.bullets], *self.skills,
                 *[c["name"] for c in data.get("certifications", [])], *[e.get("degree", "") for e in data.get("education", [])],
                 *[e.get("blurb", "") for e in data.get("experience", [])], *self.verified.keys(),
                 *[f"{k} {v}" for k, v in (data.get("languages") or {}).items()], (data.get("contact") or {}).get("headline", "")]
        self.text = "\n".join(p for p in parts if p)
        self.folded = fold(self.text)

    @property
    def years_in_product(self) -> int | None:
        """Whole years in product since the Fact bank's start date (`pm_start`), or None when it has none."""
        if not self.data.get("pm_start"):
            return None
        y, m = map(int, str(self.data["pm_start"]).split("-")[:2])
        t = date.today()
        return (t.year - y) - (1 if t.month < m else 0)

    @property
    def years_pm(self) -> int:
        return self.years_in_product or 0

    @property
    def roles(self) -> list[dict]:
        """Every role of the Fact bank, its title exactly as written."""
        return [r for exp in self.data.get("experience", []) for r in exp.get("roles", [])]

    @property
    def references(self) -> dict[str, str]:
        """What a rating may cite, by reference: each bullet by its id, then each language, education entry and
        certification (see `field_references`); with its text."""
        return {**{b.id: b.text for b in self.bullets}, **field_references(self.data)}

    def has(self, canonical: str) -> bool:
        for _, canon, variants in self.tax.terms:
            if canon == canonical:
                if canonical in self.verified:
                    return True
                return any(contains_term(self.folded, v) for v in variants)
        return contains_term(self.folded, canonical)

    def proof(self, canonical: str, held=None, fields: bool = False) -> list[str]:
        """The Fact bank bullets proving a term: those its verified equivalents list, then those naming it (in any of
        its spellings). With `fields`, also the languages, education entries and certifications naming it (by
        reference, see `references`); with `held`, only the references a CV holds."""
        refs = self.references if fields else {b.id: b.text for b in self.bullets}
        proven = [i for i in self.verified.get(canonical, []) if i in refs]
        variants = self.tax.variants(canonical)
        proven += [i for i, text in refs.items() if i not in proven and any(contains_term(fold(text), v) for v in variants)]
        return [i for i in proven if held is None or i in held]

    def mentions(self, canonical: str) -> bool:
        """Whether the Fact bank names a term anywhere, with or without proof (an empty equivalents list counts)."""
        return self.has(canonical) or canonical in (self.data.get("verified_equivalents") or {})

    def numbers(self) -> set[str]:
        return set(re.findall(r"\d+(?:[.,]\d+)?", self.text))

    def condensed(self) -> str:
        d, c = self.data, self.data.get("contact") or {}
        lines = [f"Name: {c.get('full_name', '')} — {c.get('headline', '')}",
                 f"Based in: {c.get('location')}. Years in product management: {self.years_pm}.",
                 "Summary: " + (d.get("summaries") or {}).get("default", "").strip(), "Experience:"]
        for exp in d.get("experience", []):
            for role in exp.get("roles", []):
                lines.append(f"- {role['title']} @ {exp['company']} ({role['start']} – {role['end']})")
                lines += [f"    [{b['id']}] {b['text']}" for b in role.get("bullets", [])]
        lines.append("Skills: " + "; ".join(self.skills))
        lines.append("Certifications: " + "; ".join(c["name"] for c in d.get("certifications", [])))
        lines.append("Education: " + "; ".join(e["degree"] + ", " + e["institution"] for e in d.get("education", [])))
        lines.append("Languages: " + ", ".join(f"{k} ({v})" for k, v in (d.get("languages") or {}).items()))
        if self.verified:
            lines.append("Verified equivalent terms: " + ", ".join(self.verified))
        return "\n".join(lines)
