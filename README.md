# Kiln

Fire your resume against a real job description before a recruiter does.

**Live: https://kiln.prny.tech**

Upload or paste a resume. On its own you get a **straight roast**: the skills a recruiter's keyword scan will see, and rewrites of your weakest bullets. Add a job description (optional) to also get:

- a **match score (0–100)** with the exact arithmetic shown, so you can see where every point came from;
- the skills the job names that your resume never mentions, most-repeated first;
- 3–5 **bullet rewrites** aimed at that job, keeping your facts and leaving `[X%]` placeholders instead of inventing numbers;
- a short roast of how the resume reads against the job.

The roast targets the document, never the person.

Nothing is stored. See [Privacy](#privacy).

![Kiln results](docs/screenshot.png)

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>React + Vite<br/>GitHub Pages] -- "multipart: resume file or text + JD" --> A[FastAPI on Render]
    A --> P[parsing.py<br/>pypdf, in memory]
    P --> S[skills.py<br/>~130 skills + aliases]
    S --> C[scoring.py<br/>coverage + similarity]
    A -- "1 embeddings call" --> E[(OpenRouter<br/>embedding model)]
    E -- cosine --> C
    A -- "1 chat call, JSON" --> L[(OpenRouter<br/>chat model)]
    L --> G[llm.py<br/>ground rewrites to real bullets]
    C --> R[JSON response]
    G --> R
    R --> U
```

One request does everything. Without a job description, the embedding call and scoring are skipped (`mode: "roast"`, `score: null`) and only the chat call runs. The score never depends on the chat model: if OpenRouter is down or rate-limited, you still get the score and skill gaps, plus a message that the rewrites failed.

| Path | What it does |
| --- | --- |
| `backend/app/parsing.py` | PDF/text extraction in memory, size/page/length limits, friendly errors |
| `backend/app/skills.py` | Curated skill list with aliases and tech-aware word boundaries |
| `backend/app/scoring.py` | Pure scoring functions, no network |
| `backend/app/llm.py` | OpenRouter client: embeddings, roast + rewrites, error mapping, grounding |
| `backend/app/main.py` | FastAPI routes, rate limit, CORS, body cap |
| `frontend/src/` | `App.jsx` (form), `Results.jsx` (score, breakdown, rewrites), `api.js` |
| `e2e/smoke.py` | Playwright test against a running site |

## How the score works

```
score = 100 × (0.6 × coverage + 0.4 × similarity)
```

**Coverage** = skills named in the job that also appear in the resume ÷ skills named in the job. Skills come from a hand-curated list of about 130 tech skills, each with aliases (`k8s` → Kubernetes, `Postgres` → PostgreSQL). Matching is regex-based with custom boundaries, so `C++`, `C#`, `.NET` and `Node.js` work, while `React` doesn't fire on "reactive", `Go` doesn't fire on "go-to-market", and `SQL` doesn't fire inside "PostgreSQL". Words that are also ordinary English (Go, React, Swift, Excel, Spark, REST) only match when capitalised.

**Similarity** is the cosine similarity of the two texts:

- normally from an **embedding model** via OpenRouter (`nvidia/nemotron-3.5-embed-1b:free` by default);
- if that call fails, from **word-frequency vectors** (sublinear term frequency, stopwords removed). The UI labels which method was used, because the two give different numbers.

Raw cosines are not percentages: any resume and any job description land in a narrow band. So the raw value is stretched linearly from a `[low, high]` band onto 0–1 and clamped. The bands (`SEMANTIC_BOUNDS`, `LEXICAL_BOUNDS` in `scoring.py`) come from running `backend/scripts/calibrate.py` on the fixture pairs in `backend/tests/fixtures`, from an unrelated job (a pastry chef) up to a close match.

If the job names none of the known skills, similarity is the whole score.

The response returns every part (matched and missing lists, raw cosine, bounds, weights, points), and the UI shows it as "How we got N".

## Rewrites and the roast

One chat call returns JSON: `roast`, `verdict`, `rewrites[]` and `keywords_to_add[]`. Guardrails:

- The prompt says to keep facts, not invent tools or metrics, and use `[X%]`-style placeholders.
- **Grounding:** each rewrite's `original` must match a real line of the resume (exact, or ≥ 0.8 fuzzy similarity). Rewrites of bullets the model made up are dropped.
- Suggested keywords already in the resume are filtered out.
- The roast targets the document only: the prompt forbids jokes about names, schools, gaps, age or anything personal.
- OpenRouter's `models` array gives a fallback model when the first is busy.

## Privacy

Resumes are personal data. This app:

- **does not store** resumes or job descriptions: no database, no accounts, no files. Uploads are read into memory (the multipart spool limit is raised so they don't touch disk) and discarded when the request ends;
- **does not log** their contents: logs record only error kinds such as `rate_limited`;
- **does send the text to OpenRouter**: one embedding call (match mode only) and a chat call, retried once on failure. OpenRouter routes it to the model's provider, and those providers' own retention policies apply. Free model endpoints may log prompts. Don't paste anything you wouldn't send to a third-party AI service.

The UI states this next to the submit button.

## Errors handled

| Case | What the user sees |
| --- | --- |
| Empty, too-short or too-long text | 422 with which field and the limit |
| Wrong file type (Word, binary) | 422 asking for PDF/text |
| Corrupt, encrypted or > 10-page PDF | 422 saying which |
| Scanned PDF (no text layer) | 422 suggesting pasting the text |
| File > 2 MB | Rejected in the browser, and 413 from the server |
| Embedding call fails | Score still returned using word-frequency similarity, labelled as such |
| Chat model rate-limited, timeout, bad JSON | Retried once (fallback models via OpenRouter `models`); if still failing, score returned with a banner and retry button |
| Too many requests | 429 after 8 tries per 10 minutes per IP, 25 AI-backed roasts per IP per UTC day, and 300 roasts per day site-wide (sized so the worst case, 3 OpenRouter requests per roast, stays under the 1,000/day free allowance). Invalid input doesn't count toward the daily budgets |
| OpenRouter daily free-model cap spent | Detected from `X-RateLimit-Remaining: 0` with a reset hours away: no retry, message says when it resets (midnight UTC); score still works |
| Server asleep (Render free tier) | "Kiln warming up" status while `/health` is retried |

## Run locally

```bash
cd backend
uv venv -p 3.12 && uv pip install -r requirements-dev.txt
cp .env.example .env   # then add your OPENROUTER_API_KEY
uv run --env-file .env uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm install
npm run dev            # http://localhost:5173, talks to localhost:8000
```

Without a key the app still runs: the score uses word-frequency similarity and the rewrite panel shows the error banner.

## Tests

```bash
cd backend && uv run --no-project python -m pytest -q
```

The 85 tests run with no network and no key. They cover skill-matching edge cases (C/C++/C#, .NET, Node.js vs JavaScript, Go vs "go", React vs "reactive"), the scoring arithmetic and fallback, every parse error, OpenRouter error mapping (including the daily free-model cap), the one-retry rule, rewrite grounding, the API end to end with mocked model calls, the body cap, the rate limit and the daily budgets.

There is also a browser smoke test against any running site:

```bash
uv run --with playwright --with reportlab python e2e/smoke.py https://kiln.prny.tech
```

CI (`.github/workflows/ci.yml`) runs the pytest suite, `oxlint` and the frontend build on every push and PR.

## Deploy

- **Frontend:** `.github/workflows/pages.yml` builds `frontend/` and publishes to GitHub Pages; `public/CNAME` gives `kiln.prny.tech`. The API URL is baked in at build time from `frontend/.env.production`.
- **API:** `render.yaml` is a Render Blueprint (free plan, Python 3.12, `/health` check). `OPENROUTER_API_KEY` is set in the Render dashboard (`sync: false`), never in git. `ALLOWED_ORIGINS` limits CORS to the site.

## Design choices

- **Explainable score.** A score nobody can audit is a vibe. A skill list plus a stretched cosine is simple enough to show in full on the page, and to test.
- **Embeddings for meaning, keywords for gaps.** Embeddings catch "built REST services" ≈ "API development"; the skill list gives the concrete missing items users can act on.
- **The chat model never touches the score.** It can be slow, rate-limited or wrong, and the core output still works.
- **No ML dependencies on the server.** No torch or sentence-transformers: the API fits in Render's 512 MB free tier and cold-starts faster.
- **One request, no storage.** Simpler, and nothing to leak.

## Limits

- The skill list is tech-focused and hand-maintained. Non-tech roles mostly fall back to similarity only, and synonyms not in the alias list are missed (e.g. "GitHub Actions pipelines" doesn't count as "CI/CD").
- Skills are counted as present or absent, not weighted by seniority, recency or "required vs nice-to-have".
- Similarity bounds were calibrated on a handful of fixture pairs, not a labelled dataset. Treat the score as a guide.
- Free OpenRouter models have daily request caps and can be slow. Rate limits and daily budgets are in memory: they reset when the server restarts and assume a single instance. Someone rotating many IPs is stopped only by the site-wide budget; a CAPTCHA such as Cloudflare Turnstile would be the next step.
- Grounding checks that each rewrite starts from a real bullet, not that every word of the rewrite is true. The prompt forbids added claims, but a model can still upgrade a bullet (in testing one added "zero-downtime deployments"). The UI says to drop anything untrue.
- Scanned PDFs need OCR, which isn't supported. Paste the text instead.
- Render's free tier sleeps after 15 minutes idle, so the first request can take up to a minute.
