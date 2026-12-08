# Kiln

Fire your resume against a real job description before a recruiter does.

**Live: https://kiln.prny.tech**

Upload or paste a resume to get a roast and rewrites of your weakest bullets. Add a job description (optional) to also get a 0–100 match score with the arithmetic shown, and the skills the job wants that your resume lacks.

![Kiln results](docs/screenshot.png)

## Architecture

```mermaid
flowchart LR
    U[React + Vite<br/>GitHub Pages] -- "resume + JD" --> A[FastAPI on Render]
    A --> P[parsing.py<br/>pypdf, in memory]
    P --> S[skills.py<br/>skill matching]
    S --> C[scoring.py]
    A -- embeddings --> E[(OpenRouter)]
    E --> C
    A -- chat, JSON --> L[(OpenRouter)]
    L --> G[llm.py<br/>grounded rewrites]
    C --> R[JSON response]
    G --> R
    R --> U
```

The score never depends on the chat model: if the LLM fails, you still get the score and skill gaps.

## How the score works

```
score = 100 × (0.6 × coverage + 0.4 × similarity)
```

- **Coverage:** share of the job's skills found in the resume, from a curated list of ~130 skills with aliases.
- **Similarity:** both texts are split into chunks (one per bullet or line, long lines split at sentences, boilerplate like benefits dropped). All chunks are embedded in one batched call. Each job requirement takes its best cosine against any resume line, and similarity is the average, stretched from a calibrated band onto 0–1. Falls back to word-frequency cosine of the whole texts if the embedding call fails.

Per-requirement matching avoids the dilution of one vector per document, where a strong match in three bullets gets averaged away by the rest of the page. It also powers the "least covered requirements" list. Chunks follow bullets rather than a semantic splitter, because a bullet is already one idea and per-sentence embedding would burn the free API allowance.

Each rewrite must match a real line of the resume, or it is dropped. Missing numbers become `[X%]` placeholders instead of invented ones.

## Privacy

- No database, no accounts, no files. Uploads stay in memory and are discarded after the request.
- Resume contents are never logged. Logs hold only metadata such as model, timing and error kinds.
- Text is sent to OpenRouter, whose model providers have their own retention policies. Free endpoints may log prompts.

## Run locally

```bash
cd backend
uv venv -p 3.12 && uv pip install -r requirements-dev.txt
cp .env.example .env   # add OPENROUTER_API_KEY
uv run --env-file .env uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm install
npm run dev
```

## Tests

```bash
cd backend && uv run --no-project python -m pytest -q
```

Tests run offline with mocked model calls. A Playwright smoke test runs against any live site:

```bash
uv run --with playwright --with reportlab python e2e/smoke.py https://kiln.prny.tech
```

## Limits

- The skill list is tech-focused; other roles rely mostly on similarity.
- Score bounds were calibrated on a few fixture pairs, so treat the score as a guide.
- Rewrites can still overstate a bullet. Drop anything untrue.
- Scanned PDFs aren't supported; paste the text.
- Rate limits are in memory, and Render's free tier sleeps, so the first request can take up to a minute.
