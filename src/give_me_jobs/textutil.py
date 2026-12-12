"""Small text helpers shared across modules."""
from __future__ import annotations

import functools
import html
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone

try:
    from bs4 import BeautifulSoup  # optional, nicer HTML -> text
except Exception:  # pragma: no cover
    BeautifulSoup = None


def html_to_text(s: str | None) -> str:
    if not s:
        return ""
    s = html.unescape(html.unescape(s))  # Greenhouse double-escapes content
    if BeautifulSoup is not None:
        text = BeautifulSoup(s, "html.parser").get_text("\n")
    else:
        text = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>", "\n", s, flags=re.I)
        text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


@functools.lru_cache(maxsize=2048)  # the same Fact bank bullets and postings are folded over and over
def fold(s: str | None) -> str:
    """lowercase + strip accents, for matching."""
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def fold_map(s: str | None) -> tuple[str, list[int]]:
    """`fold(s)`, with where each of its characters comes from in `s` (so a match in the folded text can be quoted
    from the original, in its own case and accents)."""
    folded, where = [], []
    for run in _ASCII_RUNS.finditer(s or ""):  # ASCII folds to itself in lower case, one for one: whole runs at once
        start, text = run.start(), run.group()
        if text.isascii():
            folded.append(text.lower())
            where.extend(range(start, run.end()))
            continue
        for i, c in enumerate(text, start):
            for f in fold(c):
                folded.append(f)
                where.append(i)
    return "".join(folded), where


_ASCII_RUNS = re.compile(r"[\x00-\x7f]+|[^\x00-\x7f]+")


def as_written(original: str, where: list[int], start: int, end: int) -> str:
    """The original text behind the folded span [start, end) (see `fold_map`)."""
    if start >= end:
        return ""
    return original[where[start]:where[end - 1] + 1]


LIST_MARKS = "-*•·"  # the marks a list item may start with


def sentences(text: str | None) -> list[str]:
    """A text's sentences, verbatim, each without its list mark."""
    out = []
    for line in (text or "").splitlines():
        out += [s.strip().lstrip(LIST_MARKS).strip() for s in re.split(r"(?<=[.!?])\s+", line.strip())]
    return [s for s in out if s]


def points(n: float) -> str:
    """Points as the Candidate reads them: 8, 8.5."""
    return f"{n:g}"


@functools.lru_cache(maxsize=4096)
def term_regex(term: str) -> re.Pattern:
    t = re.escape(fold(term)).replace(r"\ ", r"[\s\-]+")
    return re.compile(rf"(?<![a-z0-9]){t}(?![a-z0-9])")


def contains_term(text_folded: str, term: str) -> bool:
    return bool(term_regex(term).search(text_folded))


def count_term(text_folded: str, term: str) -> int:
    return len(term_regex(term).findall(text_folded))


def safe_filename(s: str, maxlen: int = 60) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    words = re.findall(r"[A-Za-z0-9]+", s)
    s = "".join(w[0].upper() + w[1:] for w in words)  # keep inner capitals: PayLatam, AI
    return s[:maxlen] or "Unknown"


def parse_date(value) -> str | None:
    """Return ISO date (YYYY-MM-DD) from ISO strings, epoch seconds or epoch ms."""
    if value in (None, "", 0):
        return None
    try:
        if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
            v = float(value)
            if v > 1e11:  # ms
                v /= 1000
            return datetime.fromtimestamp(v, tz=timezone.utc).date().isoformat()
        v = str(value).strip().replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(v).date().isoformat()
        except ValueError:
            pass
        for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(str(value).strip(), fmt).date().isoformat()
            except ValueError:
                continue
    except Exception:
        return None
    return None


def today() -> str:
    return date.today().isoformat()


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def days_old(iso_day: str | None) -> int | None:
    if not iso_day:
        return None
    try:
        return (date.today() - date.fromisoformat(iso_day[:10])).days
    except ValueError:
        return None


def add_business_days(start: date, n: int) -> date:
    d = start
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def normalize_company(name: str) -> str:
    n = fold(name)
    n = re.sub(r"\b(inc|llc|ltd|limited|gmbh|s\.?a\.?|ltda|corp|corporation|co|technologies|technology|labs|hq)\b\.?", "", n)
    return re.sub(r"[^a-z0-9]+", "", n)


def normalize_title(title: str) -> str:
    t = fold(title)
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", t)
    t = re.sub(r"\b(remote|latam|brazil|brasil|americas|worldwide|global|anywhere|contract|full[- ]?time)\b", " ", t)
    t = re.sub(r"\bsr\.?\b", "senior", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()
