"""Turn an uploaded file or pasted text into plain text. Everything stays in memory."""

import io
import re

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_PDF_PAGES = 10
MAX_RESUME_CHARS = 20_000
MAX_JD_CHARS = 15_000
MIN_RESUME_CHARS = 200
MIN_JD_CHARS = 100


class InputError(ValueError):
    """Bad user input. The message is safe to show to the user."""


def clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def extract_pdf(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise InputError("That PDF is password-protected. Remove the password or paste the text instead.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise InputError(f"That PDF has {len(reader.pages)} pages. Resumes over {MAX_PDF_PAGES} pages are not accepted.")
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except InputError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as exc:
        raise InputError("That PDF looks damaged and could not be read. Try exporting it again, or paste the text.") from exc
    text = clean(text)
    if not text:
        raise InputError("No text found in that PDF. It is probably a scanned image. Paste the text instead.")
    return text


def extract_file(filename: str, data: bytes) -> str:
    if not data:
        raise InputError("The uploaded file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise InputError("That file is over 2 MB. Upload a smaller PDF or paste the text.")
    # Trust the bytes, not the extension: a renamed file still gets the right handling.
    if data.startswith(b"%PDF-"):
        return extract_pdf(data)
    name = (filename or "").lower()
    if name.endswith((".doc", ".docx", ".pages", ".odt", ".rtf")):
        raise InputError("Word and other document formats are not supported. Save as PDF or paste the text.")
    if b"\x00" in data[:4096]:
        raise InputError("That file is not a PDF or plain text. Upload a PDF or .txt file, or paste the text.")
    try:
        return clean(data.decode("utf-8"))
    except UnicodeDecodeError:
        return clean(data.decode("latin-1"))


def check_length(text: str, label: str, minimum: int, maximum: int) -> str:
    text = clean(text or "")
    if not text:
        raise InputError(f"The {label} is empty.")
    if len(text) < minimum:
        raise InputError(f"The {label} is too short to judge ({len(text)} characters). Give at least {minimum}.")
    if len(text) > maximum:
        raise InputError(f"The {label} is too long ({len(text):,} characters). The limit is {maximum:,}.")
    return text
