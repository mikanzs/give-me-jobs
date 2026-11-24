"""Core data shapes."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field

from .textutil import normalize_company, normalize_title


@dataclass
class Job:
    source: str                 # greenhouse | lever | ashby | remotive | ... | manual
    external_id: str
    company: str
    title: str
    url: str
    description: str = ""       # plain text
    apply_url: str = ""
    location: str = ""          # raw location / candidate-location text from the source
    workplace: str = ""         # remote | hybrid | onsite | "" (unknown)
    published_at: str | None = None  # YYYY-MM-DD
    ats: str = ""               # greenhouse | lever | ashby | workable | workday | ... (detected)
    tags: list[str] = field(default_factory=list)
    salary: str = ""

    @property
    def uid(self) -> str:
        return hashlib.sha1(f"{self.source}:{self.external_id}".encode()).hexdigest()[:16]

    @property
    def dedupe_key(self) -> str:
        return f"{normalize_company(self.company)}|{normalize_title(self.title)}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["uid"] = self.uid
        d["dedupe_key"] = self.dedupe_key
        return d


ATS_SOURCES = {"greenhouse", "lever", "ashby", "workable", "smartrecruiters"}


def detect_ats(url: str) -> str:
    u = (url or "").lower()
    for needle, name in [
        ("greenhouse.io", "greenhouse"), ("lever.co", "lever"), ("ashbyhq.com", "ashby"),
        ("myworkdayjobs.com", "workday"), ("workday.com", "workday"), ("workable.com", "workable"),
        ("smartrecruiters.com", "smartrecruiters"), ("icims.com", "icims"), ("gupy.io", "gupy"),
        ("bamboohr.com", "bamboohr"), ("recruitee.com", "recruitee"), ("teamtailor.com", "teamtailor"),
        ("breezy.hr", "breezy"), ("jobvite.com", "jobvite"), ("linkedin.com", "linkedin"),
        ("wellfound.com", "wellfound"), ("personio", "personio"), ("pinpointhq.com", "pinpoint"),
    ]:
        if needle in u:
            return name
    return "unknown"
