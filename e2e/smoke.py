"""Browser smoke test for a running RoastMyCV site.

    uv run --with playwright python e2e/smoke.py https://roast.prny.tech [screenshot-dir]

Checks: pasted-text roast, PDF upload roast, and the empty-input error.
"""

import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "backend" / "tests" / "fixtures"
URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173"
SHOTS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
RESUME = (FIX / "resume_backend.txt").read_text()
JD = (FIX / "jd_backend.txt").read_text()


def shot(page, name):
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=SHOTS / f"{name}.png", full_page=True)


def make_pdf(path: Path):
    from reportlab.pdfgen import canvas
    pdf = canvas.Canvas(str(path))
    y = 800
    for line in RESUME.splitlines():
        pdf.drawString(40, y, line)
        y -= 14
    pdf.save()


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.goto(URL)
    expect(page.get_by_role("heading", level=1)).to_contain_text("real")
    # Cold start on the free host can take a minute.
    expect(page.get_by_role("status")).to_contain_text("hot", timeout=120_000)
    shot(page, "1-home")

    # Error path: nothing filled in.
    page.get_by_role("button", name="Roast it").click()
    expect(page.get_by_role("alert")).to_contain_text("Add your resume first")

    # Pasted text path.
    page.get_by_role("tab", name="Paste").click()
    page.get_by_label("Resume text").fill(RESUME)
    page.get_by_label("Job description text").fill(JD)
    page.get_by_role("button", name="Roast it").click()
    score = page.get_by_role("img", name="Match score")
    expect(score).to_be_visible(timeout=120_000)
    expect(page.get_by_text("Missing from your resume")).to_be_visible()
    expect(page.locator(".chip-miss", has_text="Kubernetes")).to_be_visible()
    print("paste:", score.get_attribute("aria-label"),
          "| rewrites:", page.locator(".rewrite").count(),
          "| llm_error:", page.locator(".warn").count() > 0)
    shot(page, "2-results-paste")

    # PDF upload path.
    pdf_path = Path(SHOTS or "/tmp") / "smoke-resume.pdf"
    make_pdf(pdf_path)
    page.get_by_role("tab", name="Upload").click()
    page.locator("#resume-file").set_input_files(str(pdf_path))
    expect(page.get_by_text("ready for the grill")).to_be_visible()
    page.get_by_role("button", name="Roast it").click()
    expect(page.get_by_role("button", name="Roast it")).to_be_enabled(timeout=120_000)
    expect(score).to_be_visible()
    print("pdf:", score.get_attribute("aria-label"))
    shot(page, "3-results-pdf")

    # Mobile layout renders.
    page.set_viewport_size({"width": 390, "height": 844})
    shot(page, "4-mobile")
    browser.close()
    print("smoke OK")
