"""Regenerate profile.example/master_cv.pdf from profile.example/master_profile.yaml.

The example CV is a plain single-column text PDF (no tables, images, columns, headers or icon glyphs), printed by
Playwright's Chromium. Run it after editing the example Fact bank:

    python scripts/build_example_cv.py
"""
from __future__ import annotations

import html
from pathlib import Path

import yaml
from playwright.sync_api import sync_playwright

EXAMPLE = Path(__file__).resolve().parents[1] / "profile.example"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]

CSS = """
@page { size: A4; margin: 16mm 18mm; }
body { font-family: Arial, Helvetica, sans-serif; font-size: 10pt; line-height: 1.3; color: #000;
       font-variant-ligatures: none; margin: 0; }
h1 { font-size: 18pt; text-align: center; margin: 0 0 2pt; }
.center { text-align: center; margin: 0; }
h2 { font-size: 11pt; margin: 10pt 0 3pt; }
.line { display: flex; justify-content: space-between; margin: 5pt 0 1pt; }
.line b { font-weight: bold; }
p { margin: 1pt 0; }
.blurb { font-style: italic; }
"""


def month(value) -> str:
    value = str(value)
    if value.lower() == "present":
        return "Present"
    year, mon = value.split("-")[:2]
    return f"{MONTHS[int(mon) - 1]} {year}"


def render(profile: dict) -> str:
    e = html.escape
    c = profile["contact"]
    out = [f"<h1>{e(c['full_name'])}</h1>", f"<p class='center'>{e(c['headline'])}</p>",
           "<p class='center'>" + e(" | ".join([c["location"], c["phone"], c["email"],
                                                c["linkedin"].replace("https://www.", "")])) + "</p>",
           "<h2>PROFILE</h2>", f"<p>{e(profile['summaries']['default'].strip())}</p>", "<h2>WORK EXPERIENCE</h2>"]
    for exp in profile["experience"]:
        out.append(f"<div class='line'><b>{e(exp['company'])}</b><span>{e(exp['location'])}</span></div>")
        out.append(f"<p class='blurb'>{e(exp['blurb'])}</p>")
        for role in exp["roles"]:
            out.append(f"<div class='line'><b>{e(role['title'])}</b>"
                       f"<span>{month(role['start'])} - {month(role['end'])}</span></div>")
            out += [f"<p>&#8226; {e(b['text'])}</p>" for b in role["bullets"]]
    out.append("<h2>EDUCATION</h2>")
    for ed in profile["education"]:
        out.append(f"<div class='line'><b>{e(ed['institution'])}</b>"
                   f"<span>{month(ed['start'])} - {month(ed['end'])}</span></div>")
        out.append(f"<p>{e(ed['degree'])}</p>")
    out.append("<h2>SKILLS</h2>")
    out += [f"<p><b>{e(cat)}:</b> {e(', '.join(items))}.</p>" for cat, items in profile["skills"].items()]
    out.append("<h2>CERTIFICATIONS</h2>")
    out += [f"<div class='line'><span>{e(cert['name'])} - {e(cert['issuer'])}</span>"
            f"<span>{month(cert['date'])}</span></div>" for cert in profile["certifications"]]
    out.append("<h2>LANGUAGES</h2>")
    out.append("<p>" + e(" | ".join(f"{k} ({v})" for k, v in profile["languages"].items())) + "</p>")
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>{e(c['full_name'])} - CV</title>"
            f"<style>{CSS}</style></head><body>{''.join(out)}</body></html>")


def main() -> None:
    profile = yaml.safe_load((EXAMPLE / "master_profile.yaml").read_text(encoding="utf-8"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_content(render(profile), wait_until="load")
        page.pdf(path=str(EXAMPLE / "master_cv.pdf"), format="A4", print_background=False, prefer_css_page_size=True)
        browser.close()
    print(f"wrote {EXAMPLE / 'master_cv.pdf'}")


if __name__ == "__main__":
    main()
