import pytest

from app.parsing import MAX_FILE_BYTES, InputError, check_length, clean, extract_file
from tests.conftest import make_pdf


def test_reads_text_pdf():
    text = extract_file("cv.pdf", make_pdf(["Jane Doe", "Built REST APIs in Python"]))
    assert "Built REST APIs in Python" in text


def test_pdf_detected_by_bytes_not_extension():
    assert "Python" in extract_file("cv.txt", make_pdf(["Python developer"]))


def test_reads_plain_text():
    assert extract_file("cv.txt", "Python dev\r\n\r\n\r\n\r\nFastAPI".encode()) == "Python dev\n\nFastAPI"


def test_latin1_text_does_not_crash():
    assert "Jos" in extract_file("cv.txt", "José".encode("latin-1"))


@pytest.mark.parametrize("name, data, message", [
    ("cv.pdf", b"", "empty"),
    ("cv.pdf", b"%PDF-1.4 garbage that is not a pdf", "damaged"),
    ("cv.docx", b"PK\x03\x04 word file", "Word"),
    ("cv.bin", b"\x00\x01\x02binary", "not a PDF"),
    ("cv.pdf", b"%PDF-" + b"0" * MAX_FILE_BYTES, "2 MB"),
])
def test_bad_files_raise_friendly_errors(name, data, message):
    with pytest.raises(InputError, match=message):
        extract_file(name, data)


def test_scanned_pdf_without_text():
    with pytest.raises(InputError, match="scanned image"):
        extract_file("scan.pdf", make_pdf([]))


def test_too_many_pages():
    with pytest.raises(InputError, match="pages"):
        extract_file("long.pdf", make_pdf(["page"], pages=11))


def test_check_length():
    with pytest.raises(InputError, match="empty"):
        check_length("   ", "resume", 10, 100)
    with pytest.raises(InputError, match="too short"):
        check_length("tiny", "resume", 10, 100)
    with pytest.raises(InputError, match="too long"):
        check_length("x" * 101, "resume", 10, 100)
    assert check_length("  long enough text  ", "resume", 10, 100) == "long enough text"


def test_clean_collapses_whitespace_and_nulls():
    assert clean("a\x00b \t  c") == "ab c"
