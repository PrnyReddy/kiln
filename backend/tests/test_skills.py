import pytest

from app.skills import count_skills, find_skills


@pytest.mark.parametrize("text, expected", [
    ("Built services in C++ and C#", {"C++", "C#"}),
    ("Wrote embedded C firmware", {"C"}),
    ("Migrated to .NET 8 and ASP.NET Core", {".NET"}),
    ("APIs in Node.js and Express.js", {"Node.js", "Express.js"}),
    ("Frontend in React with Next.js", {"React", "Next.js"}),
    ("Deployed on k8s with Helm charts", {"Kubernetes", "Helm"}),
    ("Services written in Go and golang tooling", {"Go"}),
    ("Postgres and MongoDB", {"PostgreSQL", "MongoDB"}),
    ("Set up CI/CD with GitHub Actions", {"CI/CD", "GitHub Actions"}),
    ("Built a retrieval-augmented generation pipeline over a vector store", {"RAG", "Vector Databases"}),
    ("Trained ML models", {"Machine Learning"}),
])
def test_finds_skills(text, expected):
    assert find_skills(text) == expected


@pytest.mark.parametrize("text", [
    "Good communicator who likes to go the extra mile",  # go, good
    "Reactive to customer feedback and able to react quickly",  # react, reactive
    "Led the team R&D effort at the helm of the project",  # R&D, helm
    "Owned the go-to-market plan; ready to Go to market",  # go-to-market
    "Excel at stakeholder management",  # Excel at
    "Installed guard rails on the swift delivery van",  # rails, swift
])
def test_ignores_english_words(text):
    assert find_skills(text) == set()


def test_javascript_is_not_java():
    assert find_skills("Strong JavaScript skills") == {"JavaScript"}
    assert find_skills("Strong Java skills") == {"Java"}


def test_js_inside_framework_name_is_not_javascript():
    assert "JavaScript" not in find_skills("Next.js and Vue.js")


def test_sql_inside_postgresql_is_not_sql():
    assert find_skills("PostgreSQL") == {"PostgreSQL"}


def test_multiword_alias_allows_hyphen_and_newline():
    assert "Machine Learning" in find_skills("machine-learning")
    assert "Machine Learning" in find_skills("machine\nlearning")


def test_counts_mentions():
    assert count_skills("Python, python and PYTHON")["Python"] == 3
