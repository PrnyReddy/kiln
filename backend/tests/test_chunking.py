from app.chunking import MAX_CHARS, MAX_JD_CHUNKS, MIN_CHARS, chunk, jd_chunks, resume_chunks


def test_one_chunk_per_bullet_and_drops_headers(resume):
    chunks = resume_chunks(resume)
    assert "Designed PostgreSQL schemas and query indexes for the ledger service" in chunks
    assert "EXPERIENCE" not in chunks and "SKILLS" not in chunks
    assert all(len(c) >= MIN_CHARS for c in chunks)
    assert not any(c.startswith(("-", "•")) for c in chunks)


def test_wrapped_line_rejoins_its_bullet():
    text = "- Built REST APIs in Python serving payment\n  reconciliation for 40 merchant teams\n- Wrote pytest suites for every service"
    assert chunk(text) == ["Built REST APIs in Python serving payment reconciliation for 40 merchant teams",
                           "Wrote pytest suites for every service"]


def test_inline_bullets_from_pdf_are_split():
    text = "Built REST APIs with FastAPI • Wrote pytest suites for billing • Deployed services to AWS ECS"
    assert len(chunk(text)) == 3


def test_long_paragraph_split_under_max():
    long = " ".join(f"Sentence number {i} describes a different responsibility in detail." for i in range(30))
    parts = chunk(long)
    assert len(parts) > 1 and all(len(p) <= MAX_CHARS for p in parts)


def test_jd_boilerplate_dropped_and_capped(jd):
    text = jd + "\n- Competitive salary and health insurance\n- We are an equal opportunity employer"
    chunks = jd_chunks(text)
    assert not any("salary" in c or "equal opportunity" in c for c in chunks)
    assert any("Kubernetes" in c for c in chunks)
    many = "\n".join(f"- Requirement number {i} about distributed systems" for i in range(100))
    assert len(jd_chunks(many)) == MAX_JD_CHUNKS


def test_no_usable_lines_falls_back_to_text():
    assert chunk("short\nlines\nonly") == ["short lines only"]
