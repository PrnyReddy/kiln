import io
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text()


def make_pdf(lines: list[str], pages: int = 1) -> bytes:
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf)
    for _ in range(pages):
        y = 800
        for line in lines:
            pdf.drawString(40, y, line)
            y -= 14
        pdf.showPage()
    pdf.save()
    return buf.getvalue()


@pytest.fixture
def resume() -> str:
    return fixture("resume_backend.txt")


@pytest.fixture
def jd() -> str:
    return fixture("jd_backend.txt")
