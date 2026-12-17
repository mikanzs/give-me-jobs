"""Settings loading: config/settings.yaml, the local override config/settings.local.yaml, and .env."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

import yaml


def find_root(start: Path | None = None) -> Path:
    """Project root = first parent containing config/settings.yaml (or GMJ_HOME)."""
    if os.environ.get("GMJ_HOME"):
        return Path(os.environ["GMJ_HOME"]).resolve()
    p = (start or Path.cwd()).resolve()
    for cand in [p, *p.parents]:
        if (cand / "config" / "settings.yaml").exists():
            return cand
    # fall back to the repo this file lives in (editable installs)
    here = Path(__file__).resolve()
    for cand in here.parents:
        if (cand / "config" / "settings.yaml").exists():
            return cand
    raise FileNotFoundError("config/settings.yaml not found. Run gmj from the project folder or set GMJ_HOME.")


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


EXAMPLE_PROFILE_DIR = "profile.example"  # the fictional example candidate: documentation and tests only


_SAFE_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # libyaml's safe reader when installed: much faster


def _load_yaml(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return yaml.load(fh, Loader=_SAFE_LOADER) or {}


def _load_optional_yaml(path: Path) -> Any:
    return _load_yaml(path) if path.exists() else {}


@dataclass(frozen=True)
class Thresholds:
    """The Fit scores that decide a Job's stage (Preferences `scoring.*`): at or above `apply` it is qualified, under
    `review` it is a low fit; a rules-based score under `prefilter` is never sent to the AI and gets no ATS match."""
    apply: int = 75
    review: int = 65
    prefilter: int = 45


WEEK = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")  # the days, as Task Scheduler names them, in week order


@dataclass(frozen=True)
class Schedule:
    """When the Runs happen (Preferences `schedule.*`): the weekday Run's days (in week order) and time, and the
    weekly review's day and time, in this time zone."""
    days: tuple[str, ...] = WEEK[:5]
    daily_time: str = "09:00"
    weekly_day: str = "MON"
    weekly_time: str = "08:30"
    timezone: str = "America/Sao_Paulo"


MAX_AGE_DAYS = 14  # search.max_age_days: an older posting is filtered out, unless it has no date
EXPIRE_AFTER_DAYS = 30  # search.expire_after_days: a tracked Job not applied to closes as Expired past this age
MAX_PER_DAY = 5  # apply.max_per_day: the most applications auto mode submits in a day
FOLLOW_UP_DAYS = 10  # monitor.follow_up_business_days: when to follow up on an Application with no Response


@dataclass
class Settings:
    root: Path
    raw: dict = field(default_factory=dict)

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.raw
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def with_changes(self, changes: dict[str, Any]) -> Settings:
        """These settings as they read once these changes (by dotted key) are saved on top of them."""
        return Settings(self.root, _deep_merge(self.raw, nested(changes)))

    @property
    def thresholds(self) -> Thresholds:
        """The scoring thresholds, from the Preferences, with their defaults."""
        default = Thresholds()
        return Thresholds(apply=int(self.get("scoring.apply_threshold", default.apply)),
                          review=int(self.get("scoring.review_threshold", default.review)),
                          prefilter=int(self.get("scoring.heuristic_prefilter", default.prefilter)))

    @property
    def schedule(self) -> Schedule:
        """When the Runs happen, from the Preferences, with their defaults (weekdays when no day is chosen)."""
        default = Schedule()
        chosen = self.get("schedule.days")
        chosen = {str(day).upper() for day in chosen} if isinstance(chosen, list) else set()
        return Schedule(days=tuple(day for day in WEEK if day in chosen) or default.days,
                        daily_time=str(self.get("schedule.daily_time", default.daily_time)),
                        weekly_day=str(self.get("schedule.weekly_day", default.weekly_day)),
                        weekly_time=str(self.get("schedule.weekly_time", default.weekly_time)),
                        timezone=str(self.get("schedule.timezone", default.timezone)))

    @property
    def expire_after_days(self) -> int:
        """How old a tracked Job's posting gets, in days, before a Run closes it as Expired (if not applied to)."""
        return int(self.get("search.expire_after_days", EXPIRE_AFTER_DAYS))

    @property
    def max_age_days(self) -> int:
        """The oldest posting the search considers, in days."""
        return int(self.get("search.max_age_days", MAX_AGE_DAYS))

    @property
    def max_per_day(self) -> int:
        """The most applications auto mode submits in a day."""
        return int(self.get("apply.max_per_day", MAX_PER_DAY))

    @property
    def follow_up_days(self) -> int:
        """How many business days after it was sent an Application with no Response is followed up."""
        return int(self.get("monitor.follow_up_business_days", FOLLOW_UP_DAYS))

    def path(self, key: str) -> Path:
        return (self.root / self.get(f"paths.{key}")).resolve()

    @property
    def data_dir(self) -> Path:
        d = self.path("data_dir")
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def onboarding_needed(self) -> str | None:
        """Why the Candidate's own Fact bank can't be used yet, or None when it is in place."""
        fact_bank = self.path("master_profile")
        example = (self.root / EXAMPLE_PROFILE_DIR).resolve()
        if example == fact_bank or example in fact_bank.parents:
            return (f"onboarding needed: paths.master_profile points at the fictional example candidate "
                    f"({EXAMPLE_PROFILE_DIR}/), which is never used as a real Fact bank.")
        if not fact_bank.exists():
            return (f"onboarding needed: no personal Fact bank at {self.get('paths.master_profile')}. Create your own "
                    f"profile from your CV first; the example candidate in {EXAMPLE_PROFILE_DIR}/ is never used for "
                    f"real applications.")
        return None

    @cached_property
    def profile(self) -> dict:
        """The Candidate's Fact bank; empty while onboarding is needed (never the example candidate's)."""
        return {} if self.onboarding_needed else _load_yaml(self.path("master_profile"))

    @cached_property
    def answers(self) -> dict:
        return _load_optional_yaml(self.path("answers"))

    @cached_property
    def stories(self) -> dict:
        return _load_optional_yaml(self.path("stories"))

    @cached_property
    def keywords(self) -> dict:
        return _load_yaml(self.path("keywords"))

    @cached_property
    def ats_models(self) -> dict:
        """The ATS models (shared defaults): how each applicant tracking system reads and ranks candidates."""
        return _load_yaml(self.root / (self.get("paths.ats_models") or "config/ats_models.yaml"))

    @cached_property
    def companies(self) -> list[dict]:
        """The companies to watch: the Candidate's own list (Preferences `search.companies`, which the Job board's
        Preferences page saves) when there is one, else the shared watchlist (config/companies.yaml)."""
        own = self.get("search.companies")
        if isinstance(own, list):
            return [c for c in own if isinstance(c, dict)]
        return (_load_yaml(self.path("companies")) or {}).get("companies", []) or []


def nested(changes: dict[str, Any]) -> dict:
    """Changes by dotted key ("apply.mode") as the nested sections a settings file holds them in."""
    out: dict = {}
    for dotted, value in changes.items():
        node = out
        *parents, last = dotted.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        node[last] = value
    return out


def write_yaml(path: Path, notes: str, data: dict) -> None:
    """One of the Candidate's own YAML files (their Preferences, their Application answers), written whole: its
    opening notes, then `data`. Never a half-written file, even if the board stops mid-save."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".saving")
    temporary.write_text(notes.rstrip("\n") + "\n\n" + yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
                         encoding="utf-8")
    try:
        os.replace(temporary, path)
    except OSError:  # the file stays as it was, and no half-saved copy is left beside it
        temporary.unlink(missing_ok=True)
        raise


def _deep_merge(base: dict, override: dict) -> dict:
    """`override` on top of `base`: nested sections merge key by key; lists and plain values are replaced."""
    out = dict(base)
    for k, v in override.items():
        out[k] = _deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def read_settings(root: Path) -> Settings:
    """Shared defaults (config/settings.yaml) with the Candidate's Preferences (config/settings.local.yaml) on top.

    The shared defaults file is only ever read; the Candidate's choices belong in the git-ignored local file.
    Unlike `load_settings`, the environment file is left alone.
    """
    raw = _load_yaml(root / "config" / "settings.yaml")
    local = root / "config" / "settings.local.yaml"
    if local.exists():
        raw = _deep_merge(raw, _load_yaml(local))
    return Settings(root=root, raw=raw)


def load_settings(root: Path | None = None) -> Settings:
    """`read_settings` for the project root, after loading the environment file (.env) into the process."""
    r = root or find_root()
    load_env(r / ".env")
    return read_settings(r)
