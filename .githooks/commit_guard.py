"""Commit guard (ADR-0001): refuse a commit whose staged files hold personal data or secrets.

Run by `.githooks/pre-commit`. A staged file is refused when it
  - is one of the personal paths (profile/, data/, CLAUDE.local.md, config/settings.local.yaml, any .env);
  - contains the Candidate's own name, email or phone, read at commit time from the local Fact bank's contact
    section, so this file holds no personal data (with no Fact bank, only this check is skipped);
  - contains an API-key-shaped string or a private key.
It reports the file and the kind of match, never the matched value. Never bypass it with --no-verify.
"""
from __future__ import annotations

import re
import subprocess
import sys
import unicodedata
from pathlib import Path

FACT_BANK = Path("profile") / "master_profile.yaml"

# The personal locations of ADR-0001, as staged paths (compared case-insensitively).
PERSONAL_DIRS = ("profile/", "data/")
PERSONAL_FILES = ("claude.local.md", "config/settings.local.yaml")
PERSONAL_NAMES = (".env",)  # in any folder

KEY = "API-key-shaped string"
KEY_PATTERNS = (
    (KEY, re.compile(r"(?<![A-Za-z0-9])sk-(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{20,}")),  # Anthropic, OpenAI and the like
    (KEY, re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})")),  # GitHub
    (KEY, re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),  # AWS
    (KEY, re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),  # Google
    ("private key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")),
)


class Unchecked(Exception):
    """The guard cannot check the commit, so it blocks it."""


def _git(*args: str, stdin: bytes | None = None) -> bytes:
    return subprocess.run(["git", *args], input=stdin, capture_output=True, check=True).stdout


def _staged() -> dict[str, bytes]:
    """Each staged (added or modified) path with its content as staged, not as in the working tree."""
    fields = _git("diff", "--cached", "--raw", "-z", "--no-abbrev", "--no-renames", "--diff-filter=d").split(b"\0")
    entries = [(fields[i].split(), fields[i + 1].decode("utf-8", "replace")) for i in range(0, len(fields) - 1, 2)]
    blobs = [(path, meta[3].decode()) for meta, path in entries if meta[1] != b"160000"]  # skip submodules
    out = _git("cat-file", "--batch", stdin="".join(f"{sha}\n" for _, sha in blobs).encode())
    staged, pos = {}, 0
    for path, _ in blobs:
        header_end = out.index(b"\n", pos)
        size = int(out[pos:header_end].split()[2])
        staged[path] = out[header_end + 1:header_end + 1 + size]
        pos = header_end + 1 + size + 1
    return staged


def _contact() -> dict:
    """The local Fact bank's contact section; empty when there is no Fact bank. A linked worktree never has the
    ignored profile/ folder, so it uses the main checkout's."""
    worktree = Path(_git("rev-parse", "--show-toplevel").decode().strip())
    main_checkout = Path(_git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()).parent
    fact_bank = next((root / FACT_BANK for root in (worktree, main_checkout) if (root / FACT_BANK).is_file()), None)
    if fact_bank is None:
        return {}
    try:
        import yaml
    except ImportError:
        raise Unchecked("the commit guard needs PyYAML to read the local Fact bank; run setup first.") from None
    try:  # the error text would quote the Fact bank, so it is never shown
        contact = (yaml.safe_load(fact_bank.read_text(encoding="utf-8")) or {}).get("contact") or {}
    except Exception:
        contact = None
    if not isinstance(contact, dict):
        raise Unchecked(f"the local Fact bank ({FACT_BANK.as_posix()}) is unreadable, so the contact details "
                        "cannot be checked. Fix it, then commit again.")
    return contact


def _personal(path: str) -> bool:
    path = path.casefold()
    return path.startswith(PERSONAL_DIRS) or path in PERSONAL_FILES or path.rsplit("/", 1)[-1] in PERSONAL_NAMES


def _fold(text: str) -> str:
    """Lower-case with accents dropped, so "José" and "JOSE" compare equal."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


def _contact_patterns(contact: dict) -> list[tuple[str, re.Pattern]]:
    """What to look for in folded text: the full name (and first + last name) with any spacing, the email, and the
    phone's last 8 digits with or without separators, whatever the country or area code before them."""
    value = {key: _fold(str(contact.get(key) or "")).strip() for key in
             ("full_name", "first_name", "last_name", "email", "phone")}
    patterns = []
    for name in dict.fromkeys(n for n in (value["full_name"], f"{value['first_name']} {value['last_name']}")
                              if len(n.split()) >= 2):
        patterns.append(("the Candidate's name",
                         re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, name.split())) + r"(?!\w)")))
    if value["email"]:
        patterns.append(("the Candidate's email", re.compile(re.escape(value["email"]))))
    digits = re.sub(r"\D", "", value["phone"])
    if len(digits) >= 8:
        patterns.append(("the Candidate's phone", re.compile(r"[\s().-]{0,3}".join(digits[-8:]) + r"(?!\d)")))
    return patterns


def findings(staged: dict[str, bytes], contact: dict) -> list[tuple[str, str]]:
    """(path, kind of match) for every problem in the staged files. Never the matched value itself."""
    contact_patterns = _contact_patterns(contact)
    found = []
    for path, content in staged.items():
        if _personal(path):
            found.append((path, "personal path"))
        raw = content.decode("utf-8", "ignore")
        folded = _fold(raw)
        kinds = [kind for kind, pattern in contact_patterns if pattern.search(folded)]
        kinds += [kind for kind, pattern in KEY_PATTERNS if pattern.search(raw)]
        found += [(path, kind) for kind in dict.fromkeys(kinds)]
    return found


def main() -> int:
    try:
        found = findings(_staged(), _contact())
    except Unchecked as error:
        print(f"commit blocked: {error}", file=sys.stderr)
        return 1
    if not found:
        return 0
    print("commit blocked by the commit guard (ADR-0001): personal data or a secret is staged.", file=sys.stderr)
    for path, kind in found:
        print(f"  {path}: {kind}", file=sys.stderr)
    print("Remove it or unstage the file (git restore --staged <file>), then commit again. "
          "Never bypass the guard with --no-verify.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
