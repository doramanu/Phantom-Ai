from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"

    # `python -m app.setup` asks for these four and checks them.
    SUPABASE_URL: str = Field(min_length=1)
    SUPABASE_SERVICE_ROLE_KEY: str = Field(min_length=1)
    GROQ_API_KEY: str = Field(min_length=1)
    GEMINI_API_KEY: str = Field(min_length=1)

    # Model choices (all free-tier). Override in .env when models change.
    GROQ_FAST_MODEL: str = "qwen/qwen3.8-27b"
    GROQ_SMART_MODEL: str = "qwen/qwen3.8-27b"
    GEMINI_MODEL: str = "gemini-flash-latest"
    # Last-resort fallback; a lighter model with its own capacity when the main
    # Gemini model is overloaded (503).
    GEMINI_FALLBACK_MODEL: str = "gemini-flash-lite-latest"

    # If a provider produces no first token in this long, fall back to the next.
    LLM_FIRST_TOKEN_TIMEOUT_S: float = 15.0

    # RAG (Phase 5). Embeddings use Gemini's free tier.
    EMBEDDING_MODEL: str = "gemini-embedding-001"
    MAX_UPLOAD_MB: int = 10
    MAX_DOCUMENTS_PER_USER: int = 20
    MAX_CHUNKS_PER_DOCUMENT: int = 1500
    RAG_TOP_K: int = 5

    # Guide versions and statements (roadmap step 2)
    MAX_VERSIONS_PER_DOCUMENT: int = 10
    MAX_STATEMENTS_PER_DOCUMENT: int = 200
    MAX_CHECKS_PER_DOCUMENT: int = 20
    STATEMENT_CALLS_PER_RUN: int = 30  # free-tier APIs are rate limited

    # Release tests (roadmap step 4) run on GitHub's computers. Off without a token:
    # a fine-grained one for this repository with only "Actions: read and write".
    GITHUB_RUNNER_TOKEN: str = ""
    GITHUB_RUNNER_REPO: str = ""  # owner/name
    GITHUB_RUNNER_BRANCH: str = "main"
    MAX_RELEASE_TESTS_PER_RUN: int = 20

    # Draft pull requests for fixes (roadmap step 5). Off without a token (contents
    # and pull requests, read and write) and a list of repositories it may use.
    GITHUB_PR_TOKEN: str = ""
    GITHUB_PR_REPOS: str = ""  # "owner/name,owner/other"
    # Your own login. Only this account may open those pull requests and read the
    # private ones of these repositories.
    OWNER_EMAIL: str = ""

    # Night work (roadmap step 6): look for new releases and check guides by itself
    # while the app is running. It uses the same free model limits as the chat.
    NIGHT_WORK: bool = False
    NIGHT_HOURS: str = Field("", pattern=r"^(([01]?\d|2[0-3])-([01]?\d|2[0-3]))?$")
    NIGHT_LOOK_EVERY_H: int = 20
    NIGHT_PAUSE_MIN: int = 10
    NIGHT_MAX_FIXES: int = 5

    # Long-term memory (Phase 7)
    MEMORY_TOP_K: int = 4
    MEMORY_MIN_SCORE: float = 0.6  # cosine similarity needed to recall a memory
    MEMORY_DEDUP_SCORE: float = 0.88  # at or above this, a new fact is a duplicate
    MEMORY_MAX_PER_USER: int = 200
    MEMORY_MAX_NEW_PER_TURN: int = 3

    # Request tracing (Phase 8b)
    TRACING_ENABLED: bool = True
    TRACE_MAX_PER_USER: int = 200

    # Agent mode (Phase 6)
    AGENT_MAX_STEPS: int = 4
    AGENT_TOOL_TIMEOUT_S: float = 15.0

    # Research mode: planner + parallel researchers + writer + critic (Phase 6b)
    RESEARCH_MAX_QUESTIONS: int = 3
    RESEARCH_MAX_STEPS: int = 3
    RESEARCH_CONCURRENCY: int = 2  # free-tier APIs are rate limited

    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        hide_input_in_errors=True,  # an error about one value would print the others
    )


settings = Settings()
