"""Print raw cosines for fixture pairs, to choose the stretch bounds in scoring.py.

    uv run --no-project python scripts/calibrate.py               # lexical only
    uv run --env-file .env --no-project python scripts/calibrate.py --semantic

Pick low just under the unrelated pair and high just above the strong match.
"""

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import llm  # noqa: E402
from app.scoring import lexical_cosine  # noqa: E402

FIX = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
PAIRS = [
    ("strong match", "resume_backend.txt", "jd_backend.txt"),
    ("adjacent role", "resume_backend.txt", "jd_ml.txt"),
    ("unrelated", "resume_backend.txt", "jd_unrelated.txt"),
]


async def main(semantic: bool):
    async with httpx.AsyncClient() as client:
        for label, r, j in PAIRS:
            resume, jd = (FIX / r).read_text(), (FIX / j).read_text()
            line = f"{label:14} lexical={lexical_cosine(resume, jd):.3f}"
            if semantic:
                result = await llm.embed_similarity(client, resume, jd)
                line += f" semantic={result['raw']:.3f}"
                print(line)
                for m in result["matches"]:
                    print(f"    {m['cosine']:.3f}  {m['requirement'][:70]}")
                continue
            print(line)


asyncio.run(main("--semantic" in sys.argv))
