"""Read a CV the way a simple ATS parser would, and collect layout facts for the compatibility checks."""
from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ParsedDoc:
    path: Path
    fmt: str
    text: str = ""
    pages: int = 0
    images: int = 0
    tables: int = 0
    text_boxes: int = 0
    multi_column_pages: list[int] = field(default_factory=list)
    header_footer_text: list[str] = field(default_factory=list)
    private_use_chars: int = 0
    errors: list[str] = field(default_factory=list)


_PARSED: dict[tuple[str, str], ParsedDoc] = {}  # (format, content hash) -> the file as parsed: parsing a PDF is slow


def parse(path: Path) -> ParsedDoc:
    """The file as parsed, worked out once per content: the same bytes always parse the same, wherever they are."""
    try:
        key = (path.suffix.lower(), hashlib.sha256(path.read_bytes()).hexdigest())
    except OSError:
        return _parse(path)  # unreadable: parsing says why
    if key not in _PARSED:
        doc = _parse(path)
        if doc.errors:  # a failure's words can name this very file: never reuse them for another
            return doc
        _PARSED[key] = doc
    doc = copy.deepcopy(_PARSED[key])
    doc.path = path
    return doc


def _parse(path: Path) -> ParsedDoc:
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _parse_pdf(path)
    if ext == ".docx":
        return _parse_docx(path)
    doc = ParsedDoc(path, ext.lstrip("."))
    doc.errors.append(f"unsupported format {ext}; use PDF or DOCX")
    return doc


def _parse_pdf(path: Path) -> ParsedDoc:
    import pdfplumber
    doc = ParsedDoc(path, "pdf")
    try:
        with pdfplumber.open(str(path)) as pdf:
            doc.pages = len(pdf.pages)
            texts, tops, bottoms = [], [], []
            for i, page in enumerate(pdf.pages, 1):
                texts.append(page.extract_text() or "")
                doc.images += len(page.images)
                doc.tables += len(page.find_tables())
                words = page.extract_words()
                if _looks_multicolumn(words, page.width):
                    doc.multi_column_pages.append(i)
                h = page.height
                tops.append(" ".join(w["text"] for w in words if w["bottom"] < h * 0.045))
                bottoms.append(" ".join(w["text"] for w in words if w["top"] > h * 0.955))
            doc.text = "\n".join(texts)
            # repeated top/bottom strips across pages = running header/footer
            for strip in (tops, bottoms):
                rep = [s for s in strip if s and strip.count(s) > 1]
                doc.header_footer_text += sorted(set(rep))
    except Exception as e:
        doc.errors.append(f"PDF could not be read: {e}")
    doc.private_use_chars = sum(1 for c in doc.text if 0xE000 <= ord(c) <= 0xF8FF)
    return doc


def _looks_multicolumn(words: list[dict], width: float) -> bool:
    """Two real columns = many lines whose text *starts* in the right half while other lines start at the left margin.
    Right-aligned dates/locations (short fragments) are ignored."""
    if len(words) < 40:
        return False
    lines: dict[int, list[dict]] = {}
    for w in words:
        lines.setdefault(round(w["top"] / 3), []).append(w)
    right_starts, total = 0, 0
    for ws in lines.values():
        ws.sort(key=lambda w: w["x0"])
        total += 1
        # split each visual line at gaps wider than 12% of the page
        segs, cur = [], [ws[0]]
        for a, b in zip(ws, ws[1:]):
            if b["x0"] - a["x1"] > width * 0.12:
                segs.append(cur)
                cur = []
            cur.append(b)
        segs.append(cur)
        for seg in segs:
            if seg[0]["x0"] > width * 0.42 and len(seg) >= 5:
                right_starts += 1
    return total > 0 and right_starts / total > 0.2


def _parse_docx(path: Path) -> ParsedDoc:
    import docx
    doc = ParsedDoc(path, "docx")
    try:
        d = docx.Document(str(path))
        body = [p.text for p in d.paragraphs]
        doc.tables = len(d.tables)
        for t in d.tables:
            for row in t.rows:
                body.append(" | ".join(c.text for c in row.cells))
        xml = d.element.xml
        doc.text_boxes = xml.count("<w:txbxContent")
        doc.images = len(d.inline_shapes) + xml.count("<wp:anchor")
        for s in d.sections:
            for part in (s.header, s.footer):
                t = " ".join(p.text for p in part.paragraphs).strip()
                if t:
                    doc.header_footer_text.append(t)
            cols = s._sectPr.xpath("./w:cols")
            if cols and int(cols[0].get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}num", "1")) > 1:
                doc.multi_column_pages.append(1)
        doc.text = "\n".join(body)
        doc.pages = max(1, round(len(doc.text) / 3800))
    except Exception as e:
        doc.errors.append(f"DOCX could not be read: {e}")
    doc.private_use_chars = sum(1 for c in doc.text if 0xE000 <= ord(c) <= 0xF8FF)
    return doc
