"""OpenRouter client: one batched embedding call for similarity, one chat call for the roast
and rewrites. Errors become LLMError with a message safe to show users; resume
text is never logged."""

import asyncio
import difflib
import json
import logging
import math
import os
import re
import time

import httpx

from .chunking import jd_chunks, resume_chunks

log = logging.getLogger("kiln")

BASE_URL = "https://openrouter.ai/api/v1"
EMBED_MODEL = os.getenv("EMBED_MODEL", "nvidia/nemotron-3.5-embed-1b:free")
CHAT_MODELS = [m.strip() for m in os.getenv(
    "CHAT_MODELS",
    # Fast free models where reasoning can be switched off; mandatory-reasoning models were too slow.
    "nvidia/nemotron-3.5-super-vl:free,baidu/ernie-5.5-flash-preview:free,google/gemma-4-31b-it:free").split(",") if m.strip()]
EMBED_TIMEOUT = 20.0
CHAT_TIMEOUT = 30.0
CHAT_ATTEMPTS = 2
RETRY_DELAY = 1.0


class LLMError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


def _headers() -> dict:
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        raise LLMError("config", "The server has no AI key configured.")
    return {
        "Authorization": f"Bearer {key}",
        "HTTP-Referer": "https://kiln.prny.tech",
        "X-Title": "Kiln",
    }


async def _post(client: httpx.AsyncClient, path: str, payload: dict, timeout: float) -> dict:
    try:
        resp = await client.post(f"{BASE_URL}{path}", json=payload, headers=_headers(), timeout=timeout)
    except httpx.TimeoutException as exc:
        raise LLMError("timeout", "The AI model took too long to answer.") from exc
    except httpx.HTTPError as exc:
        raise LLMError("unavailable", "Could not reach the AI provider.") from exc
    if resp.status_code == 429:
        raise rate_limit_error(resp.headers)
    if resp.status_code in (401, 402, 403):
        raise LLMError("config", "The AI provider refused the server's key or credits.")
    if resp.status_code >= 400:
        raise LLMError("unavailable", f"The AI provider returned an error ({resp.status_code}).")
    try:
        data = resp.json()
    except ValueError as exc:
        raise LLMError("bad_response", "The AI provider sent back something unreadable.") from exc
    # OpenRouter can return 200 with an error object when every upstream fails.
    if isinstance(data, dict) and data.get("error"):
        code = (data["error"] or {}).get("code")
        if code == 429:
            raise LLMError("rate_limited", "The free AI model is rate-limited right now. Try again in a minute.")
        raise LLMError("unavailable", "The AI provider could not serve this request.")
    return data


def rate_limit_error(headers, now: float | None = None) -> LLMError:
    """Tell the daily free-model cap apart from a short per-minute or upstream limit.

    OpenRouter's own 429s carry X-RateLimit-Remaining/Reset (reset in epoch ms). A reset more than
    a couple of minutes away means the daily allowance is spent, so retrying is pointless.
    """
    now = time.time() if now is None else now
    remaining, reset = headers.get("x-ratelimit-remaining"), headers.get("x-ratelimit-reset", "")
    if remaining == "0" and reset.isdigit():
        wait = int(reset) / 1000 - now
        if wait > 120:
            hours = max(1, round(wait / 3600))
            return LLMError("quota", f"Kiln has used today's free AI allowance. It resets in about {hours} "
                                     f"hour{'s' if hours != 1 else ''} (midnight UTC).")
    return LLMError("rate_limited", "The free AI model is rate-limited right now. Try again in a minute.")


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


async def embed(client: httpx.AsyncClient, texts: list[str]) -> list[list[float]]:
    """All texts in one batched request, so chunking still costs one call against the daily cap."""
    data = await _post(client, "/embeddings", {"model": EMBED_MODEL, "input": texts}, EMBED_TIMEOUT)
    try:
        rows = sorted(data["data"], key=lambda r: r.get("index", 0))
        vectors = [r["embedding"] for r in rows]
    except (KeyError, TypeError, AttributeError) as exc:
        raise LLMError("bad_response", "The embedding response was malformed.") from exc
    if len(vectors) != len(texts):
        raise LLMError("bad_response", "The embedding response was malformed.")
    return vectors


async def embed_similarity(client: httpx.AsyncClient, resume: str, jd: str) -> dict:
    """Per-requirement matching: each JD chunk's best cosine against any resume chunk.

    raw is the mean of those best matches. Whole-document embeddings dilute a strong
    match in a few bullets with everything else on the page; this does not.
    """
    r_chunks, j_chunks = resume_chunks(resume), jd_chunks(jd)
    vectors = await embed(client, r_chunks + j_chunks)
    r_vecs, j_vecs = vectors[:len(r_chunks)], vectors[len(r_chunks):]
    matches = []
    for requirement, jv in zip(j_chunks, j_vecs):
        best_i, best = max(enumerate(cosine(jv, rv) for rv in r_vecs), key=lambda p: p[1])
        matches.append({"requirement": requirement, "best_match": r_chunks[best_i], "cosine": round(best, 4)})
    return {"raw": sum(m["cosine"] for m in matches) / len(matches), "matches": matches}


SYSTEM_PROMPT = """You are Kiln: a sharp, funny, kind resume critic who also gives genuinely useful fixes.
Rules:
- Roast the DOCUMENT, never the person. Never mention or joke about names, schools, age, gender, nationality,
  employment gaps, disability or anything personal. No insults about intelligence.
- Rewrites must keep the facts of the original bullet. Never invent employers, tools, numbers or results.
  If a metric would help but is not given, write a placeholder like [X%] or [N users] for the user to fill in.
- Never add claims the original does not make (e.g. "zero-downtime", "at scale", "led the team"). Sharpen wording
  and add placeholders; do not upgrade what happened.
- Only use tools/skills in a rewrite if the original bullet or the rest of the resume shows them.
- Each "original" must be copied exactly from the resume.
Return only JSON with this shape:
{"roast": "2-3 witty sentences about how this resume reads (against the job, if one is given)",
 "verdict": "one plain sentence: the single biggest fix",
 "rewrites": [{"original": "...", "rewrite": "...", "why": "short reason"}],
 "keywords_to_add": ["terms from the job the resume lacks, only if the candidate could honestly claim them"]}
Give 3 to 5 rewrites. With a job description, pick the bullets that matter most for that job and tie each
"why" to it. Without one, pick the weakest bullets and fix impact, clarity and specificity, and return
"keywords_to_add": []."""


def _user_prompt(resume: str, jd: str | None, matched: list[str], missing: list[str]) -> str:
    if not jd:
        return f"No job description given: roast this resume on its own.\n\nRESUME:\n{resume}"
    return (
        f"JOB DESCRIPTION:\n{jd}\n\nRESUME:\n{resume}\n\n"
        f"Skills already matched by our scanner: {', '.join(matched) or 'none'}\n"
        f"Job skills our scanner did not find in the resume: {', '.join(missing) or 'none'}"
    )


def parse_json(text: str) -> dict:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise LLMError("bad_response", "The AI answer was not valid JSON.")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise LLMError("bad_response", "The AI answer was not valid JSON.") from exc


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip(" •-*–·\t").lower()


def ground_original(original: str, resume: str) -> str | None:
    """Return the resume line this 'original' refers to, or None if the model made it up."""
    target = _norm(original)
    if not target:
        return None
    lines = [ln.strip(" •-*–·\t") for ln in resume.splitlines() if ln.strip()]
    for line in lines:
        if target in _norm(line) or (_norm(line) and _norm(line) in target and len(_norm(line)) > 30):
            return line
    best = max(lines, key=lambda ln: difflib.SequenceMatcher(None, target, _norm(ln)).ratio(), default=None)
    if best and difflib.SequenceMatcher(None, target, _norm(best)).ratio() >= 0.8:
        return best
    return None


def clean_result(raw: dict, resume: str) -> dict:
    rewrites = []
    seen = set()
    for item in raw.get("rewrites") or []:
        if not isinstance(item, dict):
            continue
        original = ground_original(str(item.get("original", "")), resume)
        rewrite = str(item.get("rewrite", "")).strip()
        if not original or not rewrite or original in seen:
            continue
        seen.add(original)
        rewrites.append({"original": original, "rewrite": rewrite, "why": str(item.get("why", "")).strip()})
    resume_lower = resume.lower()
    keywords = []
    for kw in raw.get("keywords_to_add") or []:
        kw = str(kw).strip()
        if kw and kw.lower() not in resume_lower and kw.lower() not in (k.lower() for k in keywords):
            keywords.append(kw)
    return {
        "roast": str(raw.get("roast", "")).strip() or None,
        "verdict": str(raw.get("verdict", "")).strip() or None,
        "rewrites": rewrites[:5],
        "keywords_to_add": keywords[:12],
    }


RETRYABLE = {"bad_response", "rate_limited", "unavailable", "timeout"}


async def _roast_once(client: httpx.AsyncClient, payload: dict, resume: str) -> dict:
    started = time.monotonic()
    data = await _post(client, "/chat/completions", payload, CHAT_TIMEOUT)
    try:
        choice = data["choices"][0]
        content = choice["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("bad_response", "The AI answer was empty.") from exc
    # Metadata only, never content: which model answered and why it stopped.
    log.info("chat model=%s finish=%s chars=%d secs=%.1f", data.get("model"), choice.get("finish_reason"),
             len(content), time.monotonic() - started)
    result = clean_result(parse_json(content), resume)
    if not result["rewrites"] and not result["roast"]:
        raise LLMError("bad_response", "The AI answer had nothing usable in it.")
    return result


async def roast(client: httpx.AsyncClient, resume: str, jd: str | None, matched: list[str], missing: list[str]) -> dict:
    payload = {
        "models": CHAT_MODELS,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _user_prompt(resume, jd, matched, missing)},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.7,
        # Hidden reasoning used 2-4K tokens per roast and pushed slow models past the timeout; the JSON needs ~600.
        "reasoning": {"enabled": False},
        "max_tokens": 1500,
    }
    for attempt in range(CHAT_ATTEMPTS):
        try:
            return await _roast_once(client, payload, resume)
        except LLMError as exc:
            log.warning("chat attempt %d failed: %s", attempt + 1, exc.kind)
            if exc.kind not in RETRYABLE or attempt == CHAT_ATTEMPTS - 1:
                raise
            await asyncio.sleep(RETRY_DELAY)
    raise AssertionError("unreachable")
