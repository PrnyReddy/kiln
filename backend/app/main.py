"""HTTP layer: validation, rate limit, CORS, and stitching score + roast together.

Privacy: request bodies are never logged or written to disk. Uploads are read
into memory and dropped when the request ends.
"""

import asyncio
import logging
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.formparsers import MultiPartParser

from . import llm
from .parsing import (MAX_FILE_BYTES, MAX_JD_CHARS, MAX_RESUME_CHARS, MIN_JD_CHARS, MIN_RESUME_CHARS,
                      InputError, check_length, extract_file)
from .scoring import score
from .skills import find_skills

log = logging.getLogger("kiln")
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")

# Keep uploads in memory: Starlette otherwise spools parts over 1 MB to a temp file.
MultiPartParser.spool_max_size = MAX_FILE_BYTES + 1024 * 1024
MAX_BODY_BYTES = MAX_FILE_BYTES + 200 * 1024

RATE_LIMIT = int(os.getenv("RATE_LIMIT", "8"))
RATE_WINDOW = 600  # seconds
_hits: dict[str, deque] = defaultdict(deque)


def client_ip(request: Request) -> str:
    # shortcut: trusts the proxy's forwarded headers (Render), fine for a per-IP courtesy limit, not for auth.
    forwarded = request.headers.get("cf-connecting-ip") or request.headers.get("true-client-ip")
    if not forwarded and request.headers.get("x-forwarded-for"):
        forwarded = request.headers["x-forwarded-for"].split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def rate_limited(ip: str, now: float | None = None) -> bool:
    # shortcut: in-memory, per process; resets on restart. Move to Redis if this runs on more than one instance.
    now = time.monotonic() if now is None else now
    window = _hits[ip]
    while window and now - window[0] > RATE_WINDOW:
        window.popleft()
    if len(window) >= RATE_LIMIT:
        return True
    window.append(now)
    return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient() as client:
        app.state.http = client
        yield


app = FastAPI(title="Kiln API", lifespan=lifespan, docs_url=None, redoc_url=None)
origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins + ["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.middleware("http")
async def limit_body(request: Request, call_next):
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
        return JSONResponse({"detail": "That upload is too large. The limit is 2 MB."}, status_code=413)
    return await call_next(request)


@app.exception_handler(InputError)
async def input_error(_: Request, exc: InputError):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.get("/health")
async def health():
    return {"ok": True}


@app.post("/api/roast")
async def roast_endpoint(
    request: Request,
    jd_text: str = Form(""),
    resume_text: str = Form(""),
    resume_file: UploadFile | None = File(None),
):
    if rate_limited(client_ip(request)):
        return JSONResponse(
            {"detail": f"Easy there. {RATE_LIMIT} roasts per 10 minutes per person. Try again shortly."},
            status_code=429,
        )

    if resume_file is not None and resume_file.filename:
        data = await resume_file.read(MAX_FILE_BYTES + 1)
        resume = extract_file(resume_file.filename, data)
    else:
        resume = resume_text
    resume = check_length(resume, "resume", MIN_RESUME_CHARS, MAX_RESUME_CHARS)
    # The job description is optional: without it there is nothing to match, so no score, just the roast.
    jd = check_length(jd_text, "job description", MIN_JD_CHARS, MAX_JD_CHARS) if jd_text.strip() else None

    http: httpx.AsyncClient = request.app.state.http
    notes = []
    if jd:
        try:
            semantic_raw = await llm.embed_similarity(http, resume, jd)
        except llm.LLMError as exc:
            log.warning("embedding failed: %s", exc.kind)  # kind only, never content
            semantic_raw = None
            notes.append(f"Semantic similarity unavailable ({exc.message}) so a keyword-based similarity was used.")
        result = {"mode": "match", **score(resume, jd, semantic_raw)}
        matched, missing = result["coverage"]["matched"], result["coverage"]["missing"]
    else:
        result = {"mode": "roast", "score": None, "coverage": None, "similarity": None}
        matched, missing = [], []
    result["resume_skills"] = sorted(find_skills(resume))

    try:
        feedback = await asyncio.wait_for(
            llm.roast(http, resume, jd, matched, missing),
            timeout=llm.CHAT_ATTEMPTS * (llm.CHAT_TIMEOUT + llm.RETRY_DELAY) + 5)
        llm_error = None
    except (llm.LLMError, asyncio.TimeoutError) as exc:
        kind = getattr(exc, "kind", "timeout")
        log.warning("roast failed: %s", kind)
        feedback = {"roast": None, "verdict": None, "rewrites": [], "keywords_to_add": []}
        llm_error = {"kind": kind, "message": getattr(exc, "message", "The AI model took too long to answer.")}

    return {**result, **feedback, "llm_error": llm_error, "notes": notes}
