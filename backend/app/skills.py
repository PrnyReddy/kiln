"""A small, hand-curated skill list and an alias-aware matcher.

Matching is deterministic: a skill counts as present if any alias appears with
word boundaries that understand tech names (C++, C#, .NET, Node.js).
"""

import re
from collections import Counter

# canonical name -> case-insensitive aliases
SKILLS: dict[str, list[str]] = {
    # Languages
    "Python": ["python"],
    "Java": ["java"],
    "JavaScript": ["javascript", "js", "ecmascript", "es6"],
    "TypeScript": ["typescript"],
    "C++": ["c++", "cpp"],
    "C#": ["c#", "csharp"],
    "Go": ["golang"],
    "Rust": ["rust"],
    "Kotlin": ["kotlin"],
    "Scala": ["scala"],
    "Ruby": ["ruby"],
    "PHP": ["php"],
    "SQL": ["sql"],
    "Bash": ["bash", "shell scripting", "shell scripts"],
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3", "scss", "sass"],
    # Frontend
    "React": ["react.js", "reactjs"],
    "Next.js": ["next.js", "nextjs"],
    "Vue": ["vue", "vue.js", "vuejs"],
    "Angular": ["angular", "angularjs"],
    "Redux": ["redux"],
    "Tailwind CSS": ["tailwind", "tailwindcss"],
    "Vite": ["vite"],
    "React Native": ["react native"],
    "Flutter": ["flutter"],
    "iOS": ["ios"],
    "Android": ["android"],
    # Backend
    "Node.js": ["node.js", "nodejs"],
    "Express.js": ["express.js", "expressjs"],
    "FastAPI": ["fastapi"],
    "Flask": ["flask"],
    "Django": ["django"],
    "Spring Boot": ["spring boot", "spring framework", "spring mvc"],
    "Ruby on Rails": ["ruby on rails"],
    ".NET": [".net", "dotnet", "asp.net"],
    "REST APIs": ["rest api", "rest apis", "restful", "restful api", "restful apis"],
    "GraphQL": ["graphql"],
    "gRPC": ["grpc"],
    "WebSockets": ["websocket", "websockets"],
    "Microservices": ["microservice", "microservices", "micro-services"],
    "OAuth": ["oauth", "oauth2", "oauth 2.0"],
    "JWT": ["jwt", "json web token", "json web tokens"],
    "Celery": ["celery"],
    "Kafka": ["kafka"],
    "RabbitMQ": ["rabbitmq"],
    # Data stores
    "PostgreSQL": ["postgresql", "postgres"],
    "MySQL": ["mysql"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "Elasticsearch": ["elasticsearch", "elastic search", "opensearch"],
    "DynamoDB": ["dynamodb"],
    "Supabase": ["supabase"],
    "Firebase": ["firebase"],
    "NoSQL": ["nosql"],
    "Snowflake": ["snowflake"],
    "BigQuery": ["bigquery"],
    "Databricks": ["databricks"],
    # Cloud and ops
    "AWS": ["aws", "amazon web services"],
    "Azure": ["azure"],
    "GCP": ["gcp", "google cloud"],
    "Docker": ["docker", "dockerfile"],
    "Kubernetes": ["kubernetes", "k8s"],
    "Terraform": ["terraform"],
    "Ansible": ["ansible"],
    "Helm": ["helm chart", "helm charts"],
    "CI/CD": ["ci/cd", "ci cd", "continuous integration", "continuous delivery", "continuous deployment"],
    "GitHub Actions": ["github actions"],
    "Jenkins": ["jenkins"],
    "Git": ["git"],
    "Linux": ["linux", "unix"],
    "Nginx": ["nginx"],
    "Serverless": ["serverless", "aws lambda", "lambda functions", "cloud functions"],
    "Prometheus": ["prometheus"],
    "Grafana": ["grafana"],
    "Datadog": ["datadog"],
    "Observability": ["observability", "opentelemetry"],
    # AI and ML
    "Machine Learning": ["machine learning"],
    "Deep Learning": ["deep learning", "neural network", "neural networks"],
    "NLP": ["nlp", "natural language processing"],
    "Computer Vision": ["computer vision"],
    "LLMs": ["llm", "llms", "large language model", "large language models"],
    "Generative AI": ["generative ai", "genai", "gen ai"],
    "RAG": ["rag", "retrieval augmented generation", "retrieval-augmented generation"],
    "Prompt Engineering": ["prompt engineering", "prompt design"],
    "Fine-tuning": ["fine-tuning", "fine tuning", "finetuning", "lora", "qlora"],
    "AI Agents": ["ai agent", "ai agents", "agentic", "llm agents", "multi-agent"],
    "Embeddings": ["embedding", "embeddings"],
    "Vector Databases": ["vector database", "vector databases", "vector db", "vector store", "pinecone", "faiss",
                         "pgvector", "qdrant", "weaviate", "chromadb", "milvus"],
    "LangChain": ["langchain"],
    "LangGraph": ["langgraph"],
    "LlamaIndex": ["llamaindex", "llama index"],
    "Hugging Face": ["hugging face", "huggingface"],
    "OpenAI API": ["openai", "gpt-4", "gpt-4o"],
    "PyTorch": ["pytorch"],
    "TensorFlow": ["tensorflow"],
    "Keras": ["keras"],
    "scikit-learn": ["scikit-learn", "sklearn", "scikit learn"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "MLOps": ["mlops"],
    "MLflow": ["mlflow"],
    # Data
    "ETL": ["etl", "elt"],
    "Data Pipelines": ["data pipeline", "data pipelines"],
    "Apache Spark": ["apache spark", "pyspark"],
    "Airflow": ["airflow"],
    "Tableau": ["tableau"],
    "Power BI": ["power bi", "powerbi"],
    "Looker": ["looker"],
    "Statistics": ["statistics", "statistical analysis"],
    "A/B Testing": ["a/b test", "a/b tests", "a/b testing", "ab testing", "split testing"],
    # Quality
    "Unit Testing": ["unit test", "unit tests", "unit testing"],
    "pytest": ["pytest"],
    "Jest": ["jest"],
    "Playwright": ["playwright"],
    "Cypress": ["cypress"],
    "Selenium": ["selenium"],
    "TDD": ["tdd", "test-driven development", "test driven development"],
    # Engineering practice
    "System Design": ["system design"],
    "Distributed Systems": ["distributed systems", "distributed system"],
    "Data Structures & Algorithms": ["data structures", "algorithms"],
    "OOP": ["oop", "object-oriented", "object oriented"],
    "Agile": ["agile", "scrum", "kanban"],
    "Jira": ["jira"],
    "Figma": ["figma"],
}

# Names that are also common English words: only match their capitalised form.
CASE_SENSITIVE: dict[str, list[str]] = {
    "Go": [r"(?<![\w+#.\-])Go(?![\w+#\-])(?!\s+(?:to|beyond|above|live)\b)"],
    "C": [r"(?<![\w+#.\-])C(?![\w#\-]|\s*\+\+)"],
    "R": [r"(?<![\w+#.\-&])R(?![\w+#\-&'])"],
    "React": [r"(?<![\w+#.\-])React(?![\w\-])(?!\s+Native)"],
    "Swift": [r"(?<![\w+#.\-])Swift(?![\w\-])"],
    "Excel": [r"(?<![\w+#.\-])(?:Microsoft\s+)?Excel(?![\w\-])(?!\s+(?:at|in)\b)"],
    "Apache Spark": [r"(?<![\w+#.\-])Spark(?![\w\-])"],
    "REST APIs": [r"(?<![\w+#.\-])REST(?![\w\-])"],
    "ML": [r"(?<![\w+#.\-])ML(?![\w\-])"],
    "dbt": [r"(?<![\w+#.\-])dbt(?![\w\-])"],
    "Helm": [r"(?<![\w+#.\-])Helm(?![\w\-])"],
    "Ruby on Rails": [r"(?<![\w+#.\-])Rails(?![\w\-])"],
}
# "ML" is reported as Machine Learning.
CANONICAL_ALIAS = {"ML": "Machine Learning"}

_LEFT = r"(?<![\w+#.])"
_RIGHT = r"(?![\w+#])"


def _alias_regex(alias: str) -> str:
    parts = [re.escape(word) for word in alias.split(" ")]
    return _LEFT + r"[\s\-]+".join(parts) + _RIGHT


def _build() -> list[tuple[str, re.Pattern]]:
    patterns = []
    for name, aliases in SKILLS.items():
        body = "|".join(_alias_regex(a) for a in sorted(aliases, key=len, reverse=True))
        patterns.append((name, re.compile(body, re.IGNORECASE)))
    for name, regexes in CASE_SENSITIVE.items():
        patterns.append((CANONICAL_ALIAS.get(name, name), re.compile("|".join(regexes))))
    return patterns


_PATTERNS = _build()


def count_skills(text: str) -> Counter:
    """Skill name -> number of mentions in the text."""
    counts: Counter = Counter()
    for name, pattern in _PATTERNS:
        hits = len(pattern.findall(text))
        if hits:
            counts[name] += hits
    return counts


def find_skills(text: str) -> set[str]:
    return set(count_skills(text))
