"""The git-ignored local files setup creates from the shared templates (ADR-0001), never overwriting existing ones.

Only files that hold no facts about anyone are created: the environment file, empty Application answers and the
cover-letter template. The Fact bank, stories and CV are never created; the example candidate's are never copied.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import yaml

from .config import EXAMPLE_PROFILE_DIR, find_root, read_settings

ANSWERS_HEADER = """\
# Your Application answers: recurring form questions only you can answer (identity details, work eligibility,
# compensation, availability, consents). Every answer starts as null = unknown: a form that asks it is blocked and the
# question queued for you (`gmj pending`), never guessed. Fill in only what you want the agent to use.

"""


def _blank(node):
    """The same sections and questions with every answer unknown."""
    return {key: _blank(value) for key, value in node.items()} if isinstance(node, dict) else None


def create_missing(root: Path) -> list[Path]:
    """Create every missing local file from its template and return the ones created; existing files stay as they are."""
    root = Path(root).resolve()
    settings = read_settings(root)
    example = root / EXAMPLE_PROFILE_DIR
    created = []

    def create(target: Path, write) -> None:
        if target.exists():
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        write(target)
        created.append(target)

    create(root / ".env", lambda t: shutil.copyfile(root / ".env.example", t))
    example_answers = yaml.safe_load((example / "application_answers.yaml").read_text(encoding="utf-8")) or {}
    create(settings.path("answers"), lambda t: t.write_text(
        ANSWERS_HEADER + yaml.safe_dump(_blank(example_answers), sort_keys=False, allow_unicode=True),
        encoding="utf-8"))
    create(settings.path("cover_letter_template"),
           lambda t: shutil.copyfile(example / "cover_letter_template.md", t))
    return created


def main(argv: list[str] | None = None) -> None:
    """`python -m give_me_jobs.local_files [project root]`: the setup step, run by setup.ps1 and setup.sh."""
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]).resolve() if args else find_root()
    created = create_missing(root)
    for path in created:
        print(f"  created {path.relative_to(root).as_posix() if path.is_relative_to(root) else path}")
    print("  local files: every existing one left as it is" if created else "  local files: none missing, none changed")


if __name__ == "__main__":
    main()
