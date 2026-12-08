"""OpenRouter client behaviour with a fake transport: no network."""

import asyncio
import json

import httpx
import pytest

from app import llm


def run(coro):
    return asyncio.run(coro)


def client_returning(status: int, body):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body) if not isinstance(body, str) else httpx.Response(status, text=body)
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def fake_key(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")


def embedding_client(vectors_for):
    """Fake embeddings endpoint: vectors_for(text) gives each input's vector; rows come back shuffled."""
    sent = []

    def handler(request):
        texts = json.loads(request.content)["input"]
        sent.append(texts)
        rows = [{"index": i, "embedding": vectors_for(t)} for i, t in enumerate(texts)]
        return httpx.Response(200, json={"data": rows[::-1]})
    return httpx.AsyncClient(transport=httpx.MockTransport(handler)), sent


def test_embed_similarity_matches_each_requirement_to_best_chunk():
    resume = "- Built REST APIs in Python and FastAPI\n- Ran Kafka consumers for billing events"
    jd = "- Experience building Python REST APIs\n- Experience with Kubernetes in production"

    def vec(text):
        return [1.0, 0.0] if "API" in text else [0.0, 1.0] if "Kafka" in text else [0.6, 0.8]

    client, sent = embedding_client(vec)
    result = run(llm.embed_similarity(client, resume, jd))
    assert len(sent) == 1 and len(sent[0]) == 4  # one batched call for all chunks
    first, second = result["matches"]
    assert first["best_match"] == "Built REST APIs in Python and FastAPI" and first["cosine"] == pytest.approx(1.0)
    assert second["best_match"] == "Ran Kafka consumers for billing events" and second["cosine"] == pytest.approx(0.8)
    assert result["raw"] == pytest.approx(0.9)


def test_embedding_count_mismatch_is_bad_response():
    body = {"data": [{"index": 0, "embedding": [1, 0]}]}
    with pytest.raises(llm.LLMError) as err:
        run(llm.embed_similarity(client_returning(200, body), "a" * 30, "b" * 30))
    assert err.value.kind == "bad_response"


@pytest.mark.parametrize("status, body, kind", [
    (429, {"error": {"code": 429}}, "rate_limited"),
    (401, {"error": {"code": 401}}, "config"),
    (502, {"error": {"code": 502}}, "unavailable"),
    (200, "not json", "bad_response"),
    (200, {"error": {"code": 429, "message": "upstream"}}, "rate_limited"),
    (200, {"data": []}, "bad_response"),
])
def test_errors_map_to_kinds(status, body, kind):
    with pytest.raises(llm.LLMError) as err:
        run(llm.embed_similarity(client_returning(status, body), "a", "b"))
    assert err.value.kind == kind


def test_missing_key_is_config_error(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    with pytest.raises(llm.LLMError) as err:
        run(llm.embed_similarity(client_returning(200, {}), "a", "b"))
    assert err.value.kind == "config"


def test_timeout_maps_to_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with pytest.raises(llm.LLMError) as err:
        run(llm.embed_similarity(client, "a", "b"))
    assert err.value.kind == "timeout"


def test_parse_json_handles_code_fences():
    assert llm.parse_json('Sure!\n```json\n{"roast": "hi"}\n```') == {"roast": "hi"}
    with pytest.raises(llm.LLMError):
        llm.parse_json("no json here")


def test_ground_original_tolerates_bullets_and_small_edits():
    resume = "EXPERIENCE\n• Built REST APIs in Python and FastAPI for 40 teams\n- Wrote tests"
    assert llm.ground_original("Built REST APIs in Python and FastAPI for 40 teams", resume).startswith("Built REST")
    assert llm.ground_original("Built REST APIs in Python & FastAPI for 40 teams.", resume).startswith("Built REST")
    assert llm.ground_original("Led a team of 12 at Google", resume) is None


def test_roast_end_to_end_with_fake_model():
    resume = "Built REST APIs in Python and FastAPI for 40 teams\nWrote tests"
    content = ('{"roast": "Solid but sleepy.", "verdict": "Add numbers.", '
               '"rewrites": [{"original": "Wrote tests", "rewrite": "Wrote pytest suites covering [X%]", "why": "QA"}],'
               ' "keywords_to_add": ["Kubernetes"]}')
    body = {"choices": [{"message": {"content": content}}]}
    out = run(llm.roast(client_returning(200, body), resume, "jd", [], []))
    assert out["roast"] == "Solid but sleepy." and out["rewrites"][0]["original"] == "Wrote tests"


def test_roast_retries_once_after_bad_json(monkeypatch):
    monkeypatch.setattr(llm, "RETRY_DELAY", 0)
    good = ('{"roast": "Fine.", "verdict": "Add numbers.", "rewrites": '
            '[{"original": "Wrote tests", "rewrite": "Wrote pytest suites", "why": "QA"}], "keywords_to_add": []}')
    replies = iter(["not json at all", good])

    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": next(replies)}}]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    out = run(llm.roast(client, "Wrote tests\nOther line", "jd", [], []))
    assert out["roast"] == "Fine."


def test_roast_does_not_retry_config_errors(monkeypatch):
    monkeypatch.setattr(llm, "RETRY_DELAY", 0)
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(401, json={"error": {"code": 401}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with pytest.raises(llm.LLMError):
        run(llm.roast(client, "resume", "jd", [], []))
    assert len(calls) == 1


def test_roast_request_turns_reasoning_off_and_caps_tokens():
    sent = {}
    good = ('{"roast": "Fine.", "verdict": "x", "rewrites": '
            '[{"original": "Wrote tests", "rewrite": "Wrote pytest suites", "why": "QA"}], "keywords_to_add": []}')

    def handler(request):
        sent.update(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": good}}]})

    run(llm.roast(httpx.AsyncClient(transport=httpx.MockTransport(handler)), "Wrote tests\nx", None, [], []))
    assert sent["reasoning"] == {"enabled": False}
    assert sent["max_tokens"] <= 2000
    assert sent["models"] == llm.CHAT_MODELS


def test_daily_cap_is_quota_and_not_retried(monkeypatch):
    monkeypatch.setattr(llm, "RETRY_DELAY", 0)
    calls = []
    reset_ms = str(int((__import__("time").time() + 5 * 3600) * 1000))

    def handler(request):
        calls.append(1)
        return httpx.Response(429, json={"error": {"code": 429}},
                              headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": reset_ms})

    with pytest.raises(llm.LLMError) as err:
        run(llm.roast(httpx.AsyncClient(transport=httpx.MockTransport(handler)), "resume", None, [], []))
    assert err.value.kind == "quota" and "about 5 hours" in err.value.message
    assert len(calls) == 1


@pytest.mark.parametrize("headers, kind", [
    ({"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1030000"}, "rate_limited"),  # resets in 30 s
    ({"x-ratelimit-remaining": "3", "x-ratelimit-reset": "99999999999"}, "rate_limited"),
    ({}, "rate_limited"),  # upstream provider 429, no headers
    ({"x-ratelimit-remaining": "0", "x-ratelimit-reset": "4600000"}, "quota"),  # resets in 1 h
])
def test_rate_limit_error_kinds(headers, kind):
    assert llm.rate_limit_error(headers, now=1000).kind == kind
