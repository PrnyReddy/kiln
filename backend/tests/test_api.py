"""API tests with the OpenRouter calls mocked: no network, no key."""

import pytest
from fastapi.testclient import TestClient

from app import llm, main
from tests.conftest import make_pdf

GOOD_ROAST = {
    "roast": "Reads like a backend engineer who forgot Kubernetes exists.",
    "verdict": "Show production Kubernetes work.",
    "rewrites": [{
        "original": "Designed PostgreSQL schemas and query indexes for the ledger service",
        "rewrite": "Designed PostgreSQL schemas and indexes for the ledger service, cutting p95 query time by [X%]",
        "why": "The job wants strong PostgreSQL.",
    }, {
        "original": "Invented a bullet that is not in the resume at all, pure fiction",
        "rewrite": "Should be dropped",
        "why": "hallucinated",
    }],
    "keywords_to_add": ["Kubernetes", "Python", "observability"],
}


@pytest.fixture(autouse=True)
def reset_rate_limit():
    main._hits.clear()
    main._day.update(date=None, total=0, ips=main.Counter())


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c


MATCHES = [{"requirement": "Docker and Kubernetes in production on AWS",
            "best_match": "Containerised services with Docker and deployed them to AWS ECS", "cosine": 0.55},
           {"requirement": "3+ years building REST APIs with Python (FastAPI or Django)",
            "best_match": "Built REST APIs in Python and FastAPI serving payment reconciliation", "cosine": 0.8}]


def mock_llm(monkeypatch, embed=0.65, roast=GOOD_ROAST):
    async def fake_embed(_client, _r, _j):
        if isinstance(embed, Exception):
            raise embed
        return {"raw": embed, "matches": MATCHES}

    async def fake_chat(_client, resume, _j, _m, _x):
        if isinstance(roast, Exception):
            raise roast
        return llm.clean_result(roast, resume)

    monkeypatch.setattr(llm, "embed_similarity", fake_embed)
    monkeypatch.setattr(llm, "roast", fake_chat)


def test_health(client):
    assert client.get("/health").json() == {"ok": True}


def test_roast_with_pasted_text(client, monkeypatch, resume, jd):
    mock_llm(monkeypatch)
    body = client.post("/api/roast", data={"resume_text": resume, "jd_text": jd}).json()
    assert body["similarity"]["method"] == "semantic"
    assert body["similarity"]["chunks"] == 2
    assert body["similarity"]["weakest"][0]["requirement"].startswith("Docker and Kubernetes")
    assert "Kubernetes" in body["coverage"]["missing"]
    assert body["roast"].startswith("Reads like")
    assert [r["original"] for r in body["rewrites"]] == [
        "Designed PostgreSQL schemas and query indexes for the ledger service"]
    assert body["keywords_to_add"] == ["Kubernetes", "observability"]  # Python already in resume
    assert body["llm_error"] is None


def test_roast_with_pdf_upload(client, monkeypatch, resume, jd):
    mock_llm(monkeypatch)
    pdf = make_pdf(resume.splitlines())
    resp = client.post("/api/roast", data={"jd_text": jd}, files={"resume_file": ("cv.pdf", pdf, "application/pdf")})
    assert resp.status_code == 200
    assert "Python" in resp.json()["coverage"]["matched"]


def test_embedding_failure_falls_back_to_lexical(client, monkeypatch, resume, jd):
    mock_llm(monkeypatch, embed=llm.LLMError("rate_limited", "rate limited"))
    body = client.post("/api/roast", data={"resume_text": resume, "jd_text": jd}).json()
    assert body["similarity"]["method"] == "lexical"
    assert body["similarity"]["weakest"] == []
    assert body["notes"]


def test_chat_failure_still_returns_score(client, monkeypatch, resume, jd):
    mock_llm(monkeypatch, roast=llm.LLMError("rate_limited", "The free AI model is rate-limited right now."))
    resp = client.post("/api/roast", data={"resume_text": resume, "jd_text": jd})
    body = resp.json()
    assert resp.status_code == 200
    assert body["llm_error"]["kind"] == "rate_limited"
    assert body["rewrites"] == [] and isinstance(body["score"], int)


@pytest.mark.parametrize("data, message", [
    ({"resume_text": "", "jd_text": "x" * 200}, "resume is empty"),
    ({"resume_text": "x" * 300, "jd_text": "tiny jd"}, "job description is too short"),
    ({"resume_text": "short", "jd_text": "x" * 200}, "too short"),
])
def test_bad_input_is_422(client, monkeypatch, data, message):
    mock_llm(monkeypatch)
    resp = client.post("/api/roast", data=data)
    assert resp.status_code == 422
    assert message in resp.json()["detail"]


def test_scanned_pdf_is_422(client, monkeypatch, jd):
    mock_llm(monkeypatch)
    resp = client.post("/api/roast", data={"jd_text": jd}, files={"resume_file": ("s.pdf", make_pdf([]), "application/pdf")})
    assert resp.status_code == 422
    assert "scanned" in resp.json()["detail"]


def test_oversized_body_is_413(client):
    resp = client.post("/api/roast", data={"jd_text": "x"}, files={"resume_file": ("big.pdf", b"0" * (3 * 1024 * 1024))})
    assert resp.status_code == 413


def test_rate_limit(client, monkeypatch, resume, jd):
    mock_llm(monkeypatch)
    codes = [client.post("/api/roast", data={"resume_text": resume, "jd_text": jd}).status_code
             for _ in range(main.RATE_LIMIT + 1)]
    assert codes[:-1] == [200] * main.RATE_LIMIT and codes[-1] == 429


def test_rate_window_expires():
    for _ in range(main.RATE_LIMIT):
        assert not main.rate_limited("1.2.3.4", now=0)
    assert main.rate_limited("1.2.3.4", now=1)
    assert not main.rate_limited("1.2.3.4", now=main.RATE_WINDOW + 1)


def test_resume_only_is_a_plain_roast(client, monkeypatch, resume):
    calls = []

    async def no_embed(*_):
        calls.append("embed")
        raise AssertionError("no embedding without a job description")

    async def fake_chat(_client, resume_text, jd, matched, missing):
        assert jd is None and matched == [] and missing == []
        return llm.clean_result({**GOOD_ROAST, "keywords_to_add": []}, resume_text)

    monkeypatch.setattr(llm, "embed_similarity", no_embed)
    monkeypatch.setattr(llm, "roast", fake_chat)
    body = client.post("/api/roast", data={"resume_text": resume, "jd_text": "   "}).json()
    assert body["mode"] == "roast" and body["score"] is None and body["coverage"] is None
    assert {"Python", "FastAPI", "PostgreSQL"} <= set(body["resume_skills"])
    assert body["roast"] and body["rewrites"] and not calls


def test_match_mode_reports_mode(client, monkeypatch, resume, jd):
    mock_llm(monkeypatch)
    body = client.post("/api/roast", data={"resume_text": resume, "jd_text": jd}).json()
    assert body["mode"] == "match" and isinstance(body["score"], int)


def test_daily_per_ip_cap(monkeypatch):
    monkeypatch.setattr(main, "DAILY_PER_IP", 2)
    assert main.spend_daily("1.1.1.1", "2026-12-07") is None
    assert main.spend_daily("1.1.1.1", "2026-12-07") is None
    assert "roasts from you today" in main.spend_daily("1.1.1.1", "2026-12-07")
    assert main.spend_daily("2.2.2.2", "2026-12-07") is None  # other people unaffected
    assert main.spend_daily("1.1.1.1", "2026-12-08") is None  # new UTC day resets


def test_daily_total_cap(monkeypatch):
    monkeypatch.setattr(main, "DAILY_TOTAL", 3)
    for i in range(3):
        assert main.spend_daily(f"10.0.0.{i}", "2026-12-07") is None
    assert "today's roast budget" in main.spend_daily("10.0.0.99", "2026-12-07")


def test_invalid_input_does_not_spend_daily_budget(client, monkeypatch):
    mock_llm(monkeypatch)
    monkeypatch.setattr(main, "DAILY_PER_IP", 1)
    assert client.post("/api/roast", data={"resume_text": ""}).status_code == 422
    assert main._day["total"] == 0


def test_daily_cap_returns_429_via_api(client, monkeypatch, resume):
    mock_llm(monkeypatch)
    monkeypatch.setattr(main, "DAILY_PER_IP", 1)
    assert client.post("/api/roast", data={"resume_text": resume}).status_code == 200
    resp = client.post("/api/roast", data={"resume_text": resume})
    assert resp.status_code == 429 and "midnight UTC" in resp.json()["detail"]


def test_idle_ips_are_pruned(monkeypatch):
    for i in range(10_001):
        main._hits[f"ip{i}"].append(0)
    main.rate_limited("fresh", now=main.RATE_WINDOW + 10)
    assert len(main._hits) == 1
