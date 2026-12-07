import pytest

from app.scoring import COVERAGE_WEIGHT, LEXICAL_BOUNDS, lexical_cosine, score, skill_coverage, stretch, tokens
from tests.conftest import fixture


def test_coverage_lists_matched_and_missing(resume, jd):
    cov = skill_coverage(resume, jd)
    assert {"Python", "FastAPI", "PostgreSQL", "Redis", "Docker", "AWS", "pytest"} <= set(cov["matched"])
    assert {"Kubernetes", "Kafka", "Prometheus", "Grafana"} <= set(cov["missing"])
    assert cov["value"] == len(cov["matched"]) / cov["jd_skill_count"]
    assert not set(cov["matched"]) & set(cov["missing"])


def test_missing_skills_sorted_by_jd_mentions():
    jd = "Kafka, Kafka, Kafka. Also Terraform. Kafka streams."
    assert skill_coverage("Python developer", jd)["missing"] == ["Kafka", "Terraform"]


def test_stretch_clamps_and_maps_linearly():
    assert stretch(0.0, (0.2, 0.6)) == 0.0
    assert stretch(0.9, (0.2, 0.6)) == 1.0
    assert stretch(0.4, (0.2, 0.6)) == pytest.approx(0.5)


def test_lexical_cosine_bounds():
    assert lexical_cosine("python fastapi", "python fastapi") == pytest.approx(1.0)
    assert lexical_cosine("python fastapi", "butter croissant") == 0.0
    assert lexical_cosine("", "anything") == 0.0


def test_stopwords_dropped():
    assert tokens("The experience with Python and the team") == ["python"]


def test_points_add_up_to_score(resume, jd):
    result = score(resume, jd, semantic_raw=0.62)
    total = result["coverage"]["points"] + result["similarity"]["points"]
    assert abs(total - result["score"]) <= 0.6
    assert result["similarity"]["method"] == "semantic"


def test_falls_back_to_lexical_without_semantic(resume, jd):
    result = score(resume, jd, semantic_raw=None)
    assert result["similarity"]["method"] == "lexical"
    assert result["similarity"]["bounds"] == list(LEXICAL_BOUNDS)
    assert 0 <= result["score"] <= 100


def test_matching_job_beats_unrelated_job(resume, jd):
    unrelated = fixture("jd_unrelated.txt")
    assert score(resume, jd)["score"] > score(resume, unrelated)["score"] + 30


def test_no_known_skills_in_jd_uses_similarity_only(resume):
    result = score(resume, fixture("jd_unrelated.txt"))
    assert result["coverage"]["value"] is None
    assert result["coverage"]["weight"] == 0.0
    assert result["similarity"]["weight"] == 1.0


def test_weights_when_skills_present(resume, jd):
    assert score(resume, jd)["coverage"]["weight"] == COVERAGE_WEIGHT


def test_score_is_deterministic(resume, jd):
    assert score(resume, jd, 0.55) == score(resume, jd, 0.55)
