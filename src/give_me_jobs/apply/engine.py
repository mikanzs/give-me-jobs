"""Browser-driven application engine (Playwright).

Modes
  dry_run   fill everything, screenshot, never submit                       (default)
  assisted  visible browser; you review and confirm (or click Submit yourself)
  auto      submit when every guard passes; any CAPTCHA/unknown field -> stops and queues the job
A submission only counts when a confirmation page / message / application id is observed."""
from __future__ import annotations

import json
import logging
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .. import records
from ..textutil import fold, now_iso, safe_filename
from .fields import BLOCK, CHECK, FILL, SELECT, SKIP, UPLOAD, Context, Field, resolve

log = logging.getLogger("gmj.apply")

NO_AUTOMATION = {
    "linkedin": "LinkedIn Easy Apply is not automated (LinkedIn's terms forbid it) — apply manually",
    "workday": "Workday requires creating a candidate account — apply manually (assisted mode can still help)",
    "icims": "iCIMS requires an account — apply manually",
    "gupy": "Gupy requires a candidate account — apply manually",
    "wellfound": "Wellfound requires a logged-in profile — apply manually",
}
CONFIRM_TEXT = re.compile(r"thank(s| you) for (applying|your application|your interest)|application (has been |was )?(received|submitted|sent)|"
                          r"we('ve| have) received your application|successfully (submitted|applied)|your application is (in|complete)|"
                          r"candidatura (enviada|recebida)|obrigad[oa] por se candidatar", re.I)
ERROR_TEXT = re.compile(r"(this field is required|is required|please (fill|complete|select)|invalid|there (was|were) (an )?error)", re.I)
APP_ID = re.compile(r"(?:application|reference|confirmation)\s*(?:id|number|no\.?|#)\s*[:#]?\s*([A-Z0-9-]{4,})", re.I)

COLLECT_JS = r"""
() => {
  const out = [];
  const els = Array.from(document.querySelectorAll('input, textarea, select'));
  const seenRadio = new Set();
  const labelOf = (el) => {
    let label = '';
    if (el.id) { const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l) label = l.innerText; }
    if (!label && el.getAttribute('aria-label')) label = el.getAttribute('aria-label');
    if (!label && el.getAttribute('aria-labelledby')) label = el.getAttribute('aria-labelledby').split(/\s+/).map(i => (document.getElementById(i)||{}).innerText||'').join(' ');
    if (!label) { const l = el.closest('label'); if (l) label = l.innerText; }
    if (!label) { const fs = el.closest('fieldset'); if (fs) { const lg = fs.querySelector('legend'); if (lg) label = lg.innerText; } }
    if (!label) { let p = el.parentElement; for (let k = 0; k < 3 && p && !label; k++) { const l = p.querySelector('label, legend, [class*="label"]'); if (l && l.innerText.trim()) label = l.innerText; p = p.parentElement; } }
    return (label || el.getAttribute('placeholder') || el.name || '').replace(/\s+/g, ' ').trim();
  };
  els.forEach((el, i) => {
    const type = (el.getAttribute('type') || el.tagName).toLowerCase();
    if (['hidden','submit','button','image','reset','search'].includes(type)) return;
    const visible = type === 'file' || !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
    if (!visible || el.disabled) return;
    if (type === 'radio') {
      if (seenRadio.has(el.name)) return; seenRadio.add(el.name);
      const group = Array.from(document.querySelectorAll(`input[type=radio][name="${CSS.escape(el.name)}"]`));
      group.forEach((r, j) => r.setAttribute('data-gmj', `${i}-${j}`));
      const fs = el.closest('fieldset'); const legend = fs && fs.querySelector('legend');
      let q = legend ? legend.innerText : '';
      if (!q) { let p = el.parentElement; for (let k = 0; k < 4 && p && !q; k++) { const l = p.querySelector('label:not(:has(input)), legend, [class*="label"]'); if (l) q = l.innerText; p = p.parentElement; } }
      out.push({idx: String(i), tag: 'input', type: 'radio', name: el.name, label: (q||el.name).replace(/\s+/g,' ').trim(),
                required: group.some(r => r.required || r.getAttribute('aria-required') === 'true') || /\*/.test(q||''),
                options: group.map(r => labelOf(r))});
      return;
    }
    el.setAttribute('data-gmj', String(i));
    const label = labelOf(el);
    out.push({idx: String(i), tag: el.tagName.toLowerCase(), type, name: el.name || '', label: label.slice(0, 400),
              required: el.required || el.getAttribute('aria-required') === 'true' || /\*\s*$/.test(label),
              options: el.tagName === 'SELECT' ? Array.from(el.options).map(o => o.text.trim()).filter(Boolean) : []});
  });
  return out;
}
"""
CAPTCHA_JS = r"""
() => {
  const frames = Array.from(document.querySelectorAll('iframe')).map(f => f.src || '');
  const visible = frames.filter(s => /recaptcha\/api2\/(anchor|bframe)|hcaptcha\.com|challenges\.cloudflare\.com/.test(s) && !/size=invisible/.test(s));
  return visible.length > 0 || !!document.querySelector('.h-captcha, .cf-turnstile, [data-sitekey]:not([data-size="invisible"])');
}
"""


@dataclass
class ApplyResult:
    status: str                    # submitted | prepared | blocked | manual | failed | pending_verification
    detail: str = ""
    blocks: list[dict] = field(default_factory=list)
    filled: list[dict] = field(default_factory=list)
    screenshots: list[str] = field(default_factory=list)
    confirmation: str = ""
    employer_app_id: str = ""


def _title_matches(page_text: str, title: str) -> bool:
    words = [w for w in re.findall(r"[a-z]{3,}", fold(title)) if w not in {"senior", "remote", "latam", "the", "and"}]
    if not words:
        return True
    t = fold(page_text)
    return sum(w in t for w in words) / len(words) >= 0.6


def apply_to_job(job, ctx: Context, mode: str, settings, headless: bool = True) -> ApplyResult:
    ats = job["ats"] or "unknown"
    if ats in NO_AUTOMATION:
        return ApplyResult("manual", NO_AUTOMATION[ats])
    try:
        from playwright.sync_api import TimeoutError as PWTimeout, sync_playwright
    except ImportError:
        return ApplyResult("failed", "Playwright not installed: pip install playwright && playwright install chromium")

    shots_dir = settings.root / settings.get("apply.screenshot_dir", "data/screenshots")
    shots_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{safe_filename(job['company'])}_{job['uid'][:8]}_{now_iso().replace(':', '')}"
    res = ApplyResult("failed")
    interactive = mode == "assisted" and sys.stdin.isatty()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless and not interactive)
        page = browser.new_page(viewport={"width": 1280, "height": 1800})
        try:
            page.goto(job["apply_url"] or job["url"], wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2500)
            _open_form(page)
            if re.search(r"(sign in|log in|create an account|create account)", page.inner_text("body")[:4000], re.I) \
                    and page.query_selector("input[type=password]"):
                return ApplyResult("manual", "site requires an account login — apply manually")
            if not _title_matches(page.inner_text("body"), job["title"]):
                return ApplyResult("blocked", "application page does not show the expected job title",
                                   blocks=[{"question": "verify page", "reason": records.PAGE_NOT_CONFIRMED}])
            frame = _form_frame(page)
            fields = [Field(**{k: v for k, v in f.items() if k in Field.__dataclass_fields__}) for f in frame.evaluate(COLLECT_JS)]
            if not fields:
                return ApplyResult("blocked", "no form fields found (custom portal?)", blocks=[{"question": "form", "reason": records.NO_FIELDS}])
            plan = [(f, resolve(f, ctx)) for f in fields]
            res.blocks = [{"question": f.label or f.name, "field_type": f.type, "options": f.options, "reason": r.reason}
                          for f, r in plan if r.action == BLOCK]
            if res.blocks:
                res.status, res.detail = "blocked", records.QUESTIONS_WAITING.write(count=len(res.blocks))
                res.screenshots.append(_shot(page, shots_dir / f"{stem}_blocked.png"))
                return res
            for f, r in plan:
                _apply_field(frame, f, r)
                if r.action != SKIP:
                    res.filled.append({"label": f.label, "action": r.action,
                                       "value": "(file)" if r.action == UPLOAD else (r.value or "")[:200], "why": r.reason})
            page.wait_for_timeout(800)
            empty = _unfilled_required(frame)
            if empty:
                res.status, res.detail = "blocked", "could not fill: " + ", ".join(empty[:5])
                res.blocks = [{"question": q, "field_type": "unknown", "options": [], "reason": "filling failed (custom widget)"} for q in empty]
                res.screenshots.append(_shot(page, shots_dir / f"{stem}_unfilled.png"))
                return res
            res.screenshots.append(_shot(page, shots_dir / f"{stem}_filled.png"))
            captcha = frame.evaluate(CAPTCHA_JS)

            if mode == "dry_run" or (mode == "assisted" and not interactive):
                res.status = "prepared"
                res.detail = "form filled, not submitted (dry run)" if mode == "dry_run" else "prepared — run `gmj apply <id> --mode assisted` in a terminal to review and submit"
                return res
            if mode == "auto" and captcha:
                res.status, res.detail = "prepared", "CAPTCHA present — needs you (run assisted mode); never bypassed"
                return res
            if interactive:
                print(f"\n>>> Review the form for {job['company']} — {job['title']} in the browser window.")
                for x in res.filled:
                    print(f"   - {x['label'][:60]!r}: {x['value'][:70]!r}  ({x['why']})")
                ans = input(">>> Type 'submit' to submit, 'manual' if you will click Submit yourself, anything else to cancel: ").strip().lower()
                if ans == "submit":
                    _click_submit(frame)
                elif ans != "manual":
                    res.status, res.detail = "prepared", "cancelled by you"
                    return res
            else:
                _click_submit(frame)
            res = _await_confirmation(page, frame, res, settings, shots_dir, stem, interactive)
        except PWTimeout as e:
            res.status, res.detail = "failed", f"timeout: {e}"
        except Exception as e:  # never crash the daily run
            res.status, res.detail = "failed", f"{type(e).__name__}: {e}"
            try:
                res.screenshots.append(_shot(page, shots_dir / f"{stem}_error.png"))
            except Exception:
                pass
        finally:
            browser.close()
    return res


def _open_form(page) -> None:
    """Lever/Ashby/Greenhouse pages sometimes need an 'Apply' click to show the form."""
    if page.query_selector("input[type=file]") or page.query_selector("form input[type=email]"):
        return
    for sel in ["a:has-text('Apply for this job')", "button:has-text('Apply for this job')", "a:has-text('Apply now')",
                "button:has-text('Apply now')", "a:has-text('Apply')", "button:has-text('Apply')", "[data-testid*=apply]"]:
        for el in page.query_selector_all(sel):
            label = (el.inner_text() or "").lower()
            if not el.is_visible() or re.search(r"linkedin|indeed|google|seek|glassdoor", label):
                continue  # never use third-party "apply with ..." sign-ins
            el.click()
            page.wait_for_timeout(2500)
            return


def _form_frame(page):
    """Embedded Greenhouse/Lever forms live inside an iframe on company sites."""
    if page.query_selector("input[type=email], input[type=file]"):
        return page
    for fr in page.frames:
        try:
            if fr.query_selector("input[type=email], input[type=file]"):
                return fr
        except Exception:
            continue
    return page


def _apply_field(frame, f: Field, r) -> None:
    sel = f"[data-gmj='{f.idx}']"
    if r.action == FILL:
        el = frame.query_selector(sel)
        if el.get_attribute("role") == "combobox":
            el.click()
            el.fill(r.value)
            frame.wait_for_timeout(600)
            el.press("Enter")
        else:
            el.fill(r.value)
    elif r.action == UPLOAD:
        frame.set_input_files(sel, r.value)
        frame.wait_for_timeout(1500)
    elif r.action == SELECT:
        if f.type == "radio":
            j = f.options.index(r.value)
            frame.check(f"[data-gmj='{f.idx}-{j}']")
        else:
            frame.select_option(sel, label=r.value)
    elif r.action == CHECK:
        frame.check(sel)


def _unfilled_required(frame) -> list[str]:
    return frame.evaluate(r"""() => Array.from(document.querySelectorAll('[data-gmj]')).filter(el => {
        const req = el.required || el.getAttribute('aria-required') === 'true';
        if (!req) return false;
        if (el.type === 'radio') { return !document.querySelector(`input[type=radio][name="${CSS.escape(el.name)}"]:checked`); }
        if (el.type === 'checkbox') return !el.checked;
        if (el.type === 'file') return !(el.files && el.files.length);
        return !String(el.value || '').trim();
      }).map(el => (el.labels && el.labels[0] ? el.labels[0].innerText : (el.getAttribute('aria-label') || el.name || 'field')).trim())
        .filter((v, i, a) => a.indexOf(v) === i)""")


def _click_submit(frame) -> None:
    for sel in ["button[type=submit]", "input[type=submit]", "button:has-text('Submit application')",
                "button:has-text('Submit Application')", "button:has-text('Submit')", "button:has-text('Send application')",
                "button:has-text('Enviar')"]:
        el = frame.query_selector(sel)
        if el and el.is_visible():
            el.click()
            return
    raise RuntimeError("submit button not found")


def _await_confirmation(page, frame, res: ApplyResult, settings, shots_dir: Path, stem: str, interactive: bool) -> ApplyResult:
    timeout_ms = int(settings.get("apply.confirmation_timeout_s", 25)) * 1000 * (12 if interactive else 1)
    waited = 0
    while waited < timeout_ms:
        page.wait_for_timeout(1500)
        waited += 1500
        texts = []
        for fr in [page, *page.frames]:
            try:
                texts.append(fr.inner_text("body")[:20000])
            except Exception:
                continue
        blob = "\n".join(texts)
        m = CONFIRM_TEXT.search(blob)
        url_ok = re.search(r"confirmation|thank|success|submitted|applied", page.url, re.I)
        if m or url_ok:
            res.status = "submitted"
            res.confirmation = (m.group(0) if m else f"confirmation URL {page.url}")[:200]
            idm = APP_ID.search(blob)
            res.employer_app_id = idm.group(1) if idm else ""
            res.detail = records.CONFIRMATION_SEEN.write(seen=f"'{res.confirmation}'")
            res.screenshots.append(_shot(page, shots_dir / f"{stem}_confirmation.png"))
            return res
        if waited > 6000 and ERROR_TEXT.search(blob) and not interactive:
            res.status, res.detail = "failed", "form shows validation errors after submit"
            res.screenshots.append(_shot(page, shots_dir / f"{stem}_errors.png"))
            return res
    res.status = "pending_verification"
    res.detail = "submit clicked but no confirmation seen — will be confirmed by email monitor or by you"
    res.screenshots.append(_shot(page, shots_dir / f"{stem}_after_submit.png"))
    return res


def _shot(page, path: Path) -> str:
    page.screenshot(path=str(path), full_page=True)
    return str(path)


def log_result(tracker, job, res: ApplyResult) -> None:
    tracker.event(job["uid"], f"apply_{res.status}", json.dumps({"detail": res.detail, "filled": res.filled,
                                                                  "screenshots": res.screenshots}, ensure_ascii=False)[:8000])
    tracker.commit()
