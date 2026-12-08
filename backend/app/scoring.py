"""The match score. Pure functions, no network: the caller passes in the semantic
similarity (or None when the embedding call failed).

score = 100 * (COVERAGE_WEIGHT * coverage + SIMILARITY_WEIGHT * similarity)

coverage   = JD skills found in the resume / JD skills found in the JD
similarity = raw cosine mapped linearly from [low, high] onto [0, 1], clamped.
             Semantic raw = mean over JD requirement chunks of the best cosine
             against any resume chunk (see llm.embed_similarity). Raw cosines sit
             in a narrow band, so the raw number is not a percentage; the bounds
             stretch that band.
If the JD names no known skills, similarity is the whole score.
"""

import math
import re
from collections import Counter

from .skills import count_skills

COVERAGE_WEIGHT = 0.6
SIMILARITY_WEIGHT = 0.4

# (low, high) cosine bounds per method. Calibrated with scripts/calibrate.py on
# the fixture pairs in tests/fixtures: low ~ unrelated pair, high ~ strong match.
SEMANTIC_BOUNDS = (0.12, 0.50)  # chunked fixtures: unrelated 0.14, adjacent 0.27, strong 0.45
LEXICAL_BOUNDS = (0.05, 0.45)  # fixtures: unrelated 0.00, adjacent 0.13, strong 0.39

STOPWORDS = frozenset("""
a about above across after again against all also am an and any are as at be because been before being below
between both but by can could did do does doing down during each etc few for from further had has have having he
her here hers him his how i if in into is it its itself just like many may me more most must my no nor not of off
on once only or other our ours out over own per same she should so some such than that the their theirs them then
there these they this those through to too under until up us very via was we were what when where which while who
whom why will with within would you your yours
experience experienced years year work working worked team teams strong ability able role responsibilities
responsible including include includes using use used well new good great plus preferred required requirements
skills skill knowledge understanding etc candidate candidates job position company join looking opportunity
""".split())

_TOKEN = re.compile(r"[a-z][a-z0-9+#]*(?:[.\-/][a-z0-9+#]+)*")


def tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if len(t) > 1 and t not in STOPWORDS]


def lexical_cosine(a: str, b: str) -> float:
    """Cosine of sublinear term-frequency vectors, stopwords removed.

    Not TF-IDF: IDF over just two documents would down-weight exactly the terms
    they share, which is the signal we want.
    """
    va = {t: 1 + math.log(c) for t, c in Counter(tokens(a)).items()}
    vb = {t: 1 + math.log(c) for t, c in Counter(tokens(b)).items()}
    dot = sum(w * vb[t] for t, w in va.items() if t in vb)
    norm = math.sqrt(sum(w * w for w in va.values())) * math.sqrt(sum(w * w for w in vb.values()))
    return dot / norm if norm else 0.0


def stretch(raw: float, bounds: tuple[float, float]) -> float:
    low, high = bounds
    return min(1.0, max(0.0, (raw - low) / (high - low)))


def skill_coverage(resume: str, jd: str) -> dict:
    jd_counts = count_skills(jd)
    resume_counts = count_skills(resume)
    matched = [s for s in jd_counts if s in resume_counts]
    # Missing skills the JD repeats most come first: they matter most to the reader.
    missing = sorted((s for s in jd_counts if s not in resume_counts), key=lambda s: (-jd_counts[s], s))
    return {
        "value": len(matched) / len(jd_counts) if jd_counts else None,
        "matched": sorted(matched),
        "missing": missing,
        "jd_skill_count": len(jd_counts),
        "resume_only": sorted(s for s in resume_counts if s not in jd_counts),
    }


WEAKEST_SHOWN = 5


def weakest(matches: list[dict], bounds: tuple[float, float] = SEMANTIC_BOUNDS) -> list[dict]:
    """The JD requirements the resume covers least, weakest first, each with its stretched strength."""
    ranked = sorted(matches, key=lambda m: m["cosine"])[:WEAKEST_SHOWN]
    return [{**m, "value": round(stretch(m["cosine"], bounds), 4)} for m in ranked]


def score(resume: str, jd: str, semantic_raw: float | None = None, matches: list[dict] | None = None) -> dict:
    coverage = skill_coverage(resume, jd)
    if semantic_raw is not None:
        method, raw, bounds = "semantic", semantic_raw, SEMANTIC_BOUNDS
    else:
        method, raw, bounds = "lexical", lexical_cosine(resume, jd), LEXICAL_BOUNDS
    similarity = stretch(raw, bounds)

    if coverage["value"] is None:
        weights = {"coverage": 0.0, "similarity": 1.0}
        total = similarity
    else:
        weights = {"coverage": COVERAGE_WEIGHT, "similarity": SIMILARITY_WEIGHT}
        total = COVERAGE_WEIGHT * coverage["value"] + SIMILARITY_WEIGHT * similarity

    return {
        "score": round(100 * total),
        "coverage": {**coverage, "weight": weights["coverage"],
                     "points": round(100 * weights["coverage"] * (coverage["value"] or 0), 1)},
        "similarity": {
            "method": method,
            "raw": round(raw, 4),
            "bounds": list(bounds),
            "value": round(similarity, 4),
            "weight": weights["similarity"],
            "points": round(100 * weights["similarity"] * similarity, 1),
            "chunks": len(matches) if matches and method == "semantic" else None,
            "weakest": weakest(matches, bounds) if matches and method == "semantic" else [],
        },
    }
