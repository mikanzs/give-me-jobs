"""ATS-friendly DOCX renderer: single column, real text, standard headings, contact info in the body (not the header)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.shared import Inches, Pt

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def fmt_month(v) -> str:
    v = str(v)
    if v.lower() == "present":
        return "Present"
    y, m = v.split("-")[:2]
    return f"{MONTHS[int(m) - 1]} {y}"


def _doc(font_size: float = 10.5) -> Document:
    d = Document()
    for s in d.sections:
        s.left_margin = s.right_margin = Inches(0.75)
        s.top_margin = s.bottom_margin = Inches(0.6)
    st = d.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(font_size)
    st.paragraph_format.space_after = Pt(2)
    return d


def _heading(d: Document, text: str) -> None:
    p = d.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run(text.upper())
    r.bold = True
    r.font.size = Pt(11.5)


def _right_tab_line(d: Document, left: str, right: str, bold_left: bool = True, italic: bool = False) -> None:
    p = d.add_paragraph()
    width = d.sections[0].page_width - d.sections[0].left_margin - d.sections[0].right_margin
    p.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
    r = p.add_run(left)
    r.bold = bold_left
    r.italic = italic
    p.add_run("\t" + right)


def render_cv(cv: dict, out_path: Path) -> Path:
    d = _doc()
    c = cv["contact"]
    p = d.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(c["full_name"])
    r.bold = True
    r.font.size = Pt(18)
    p = d.add_paragraph(cv.get("headline") or c.get("headline", ""))
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = d.add_paragraph(" | ".join(x for x in [c.get("location"), c.get("phone"), c.get("email"),
                                                c.get("linkedin", "").replace("https://www.", "")] if x))
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    _heading(d, "Profile")
    d.add_paragraph(cv["summary"].strip())

    _heading(d, "Work Experience")
    for exp in cv["experience"]:
        _right_tab_line(d, exp["company"], exp.get("location", ""))
        if exp.get("blurb"):
            bp = d.add_paragraph()
            bp.add_run(exp["blurb"]).italic = True
        for role in exp["roles"]:
            _right_tab_line(d, role["title"], f"{fmt_month(role['start'])} - {fmt_month(role['end'])}")
            for b in role["bullets"]:
                d.add_paragraph(b, style="List Bullet")

    _heading(d, "Education")
    for e in cv.get("education", []):
        _right_tab_line(d, e["institution"], f"{fmt_month(e['start'])} - {fmt_month(e['end'])}")
        d.add_paragraph(e["degree"])

    _heading(d, "Skills")
    for cat, items in cv.get("skills", {}).items():
        p = d.add_paragraph()
        p.add_run(f"{cat}: ").bold = True
        p.add_run(", ".join(items) + ".")

    if cv.get("certifications"):
        _heading(d, "Certifications")
        for cert in cv["certifications"]:
            _right_tab_line(d, f"{cert['name']} - {cert['issuer']}", fmt_month(cert["date"]), bold_left=False)

    if cv.get("languages"):
        _heading(d, "Languages")
        d.add_paragraph(" | ".join(f"{k} ({v})" for k, v in cv["languages"].items()))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(out_path))
    return out_path


def render_letter(paragraphs: list[tuple[str, str]], out_path: Path) -> Path:
    """paragraphs: list of (style, text) where style in normal|bold|italic|center|center_bold."""
    d = _doc(11)
    for style, text in paragraphs:
        p = d.add_paragraph()
        if style.startswith("center"):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(text)
        r.bold = "bold" in style
        r.italic = "italic" in style
        p.paragraph_format.space_after = Pt(6)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(out_path))
    return out_path


def to_pdf(docx_path: Path) -> Path | None:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return None
    subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(docx_path.parent), str(docx_path)],
                   check=False, capture_output=True, timeout=120)
    pdf = docx_path.with_suffix(".pdf")
    return pdf if pdf.exists() else None
