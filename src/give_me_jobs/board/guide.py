"""The guide for the sites the agent can't read (more-sources 05), as the board shows it: the README's own section,
so the README stays its one source, turned into a plain page. The Preferences sources list links here."""
from __future__ import annotations

import html
import re
from pathlib import Path

import give_me_jobs

HREF = "/guide/sites-the-agent-cant-read"
LABEL = "How to use the sites the agent can't read"
HEADING = "## Sites the agent can't read"
MISSING = "The guide is in README.md, section \"Sites the agent can't read\"; this folder has no README.md."
STYLE = """
  :root { color-scheme: light dark; --bg: #f6f7f9; --fg: #1d2330; --muted: #5b6475; --code: #e9ecf1; }
  @media (prefers-color-scheme: dark) { :root { --bg: #15181e; --fg: #e4e7ec; --muted: #a3abb9; --code: #262b34; } }
  body { background: var(--bg); color: var(--fg); font: 15px/1.55 system-ui, sans-serif; margin: 0; }
  main { max-width: 760px; margin: 0 auto; padding: 24px 20px 48px; }
  h1 { font-size: 22px; margin: 0 0 12px; }
  li { margin: 4px 0; }
  code { background: var(--code); border-radius: 4px; padding: 1px 5px; font-size: 13px; }
  .from { color: var(--muted); font-size: 13px; }
"""


def _readme(root: Path) -> str | None:
    """The README of the workspace, or else of the folder the agent runs from."""
    for folder in (root, Path(give_me_jobs.__file__).resolve().parents[2]):
        path = folder / "README.md"
        if path.is_file():
            return path.read_text(encoding="utf-8")
    return None


def section(root: Path) -> str | None:
    """The README's section on the sites the agent can't read, as written; None when there is no README with it."""
    text = _readme(root)
    if text is None or HEADING not in text:
        return None
    start = text.index(HEADING)
    end = text.find("\n## ", start + 1)
    return text[start:] if end < 0 else text[start:end]


def _inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"`\1`", text)  # a file in the repository: named, not linked (the board doesn't serve it)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", text)


def page(markdown: str, nonce: str) -> str:
    """The section as a plain page: its heading, paragraphs and lists (the only markup it uses)."""
    blocks: list[tuple[str, list[str]]] = []  # (p | ul | ol, items), a list item's wrapped lines joined
    for line in markdown.splitlines():
        if not line.strip():
            blocks.append(("", []))
            continue
        bullet = re.match(r"(-|\d+\.) (.*)", line)
        if line.startswith("## "):
            blocks.append(("h1", [line[3:]]))
        elif bullet:
            kind = "ul" if bullet.group(1) == "-" else "ol"
            if not blocks or blocks[-1][0] != kind:
                blocks.append((kind, []))
            blocks[-1][1].append(bullet.group(2))
        elif line.startswith(" ") and blocks and blocks[-1][0] in ("ul", "ol"):
            blocks[-1][1][-1] += " " + line.strip()
        elif blocks and blocks[-1][0] == "p":
            blocks[-1][1][0] += " " + line.strip()
        else:
            blocks.append(("p", [line.strip()]))
    body = []
    for kind, items in blocks:
        if kind in ("h1", "p"):
            body.append(f"<{kind}>{_inline(items[0])}</{kind}>")
        elif kind:
            body.append(f"<{kind}>" + "".join(f"<li>{_inline(i)}</li>" for i in items) + f"</{kind}>")
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>Sites the agent can't read · give-me-jobs</title><style nonce=\"{nonce}\">{STYLE}</style></head>"
            f"<body><main>{''.join(body)}<p class=\"from\">From README.md, the project's guide.</p></main></body>"
            "</html>\n")
