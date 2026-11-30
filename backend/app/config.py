import os
import tempfile
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_STORAGE = (
    os.path.join(tempfile.gettempdir(), "datasets")
    if os.name == "nt"
    else "/tmp/datasets"
)
_DEFAULT_REPORTS = (
    os.path.join(tempfile.gettempdir(), "reports")
    if os.name == "nt"
    else "/tmp/reports"
)


class Settings(BaseSettings):
    openrouter_api_key: str = Field(default="", alias="OPENROUTER_API_KEY")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    openrouter_model: str = Field(default="nvidia/nemotron-3-ultra-550b-a55b:free", alias="OPENROUTER_MODEL")
    openrouter_embedding_model: str = Field(
        default="nvidia/llama-nemotron-embed-vl-1b-v2:free",
        alias="OPENROUTER_EMBEDDING_MODEL",
    )

    max_upload_mb: int = Field(default=50, alias="MAX_UPLOAD_MB")

    # Local filesystem storage (used as fallback when Redis is not configured)
    storage_dir: str = Field(default=_DEFAULT_STORAGE, alias="STORAGE_DIR")
    reports_dir: str = Field(default=_DEFAULT_REPORTS, alias="REPORTS_DIR")

    cors_origins: str = Field(
        default="http://localhost:5173,http://localhost:3000", alias="CORS_ORIGINS"
    )

    # Upstash Redis (serverless-friendly, HTTP-based)
    upstash_redis_rest_url: str = Field(default="", alias="UPSTASH_REDIS_REST_URL")
    upstash_redis_rest_token: str = Field(default="", alias="UPSTASH_REDIS_REST_TOKEN")

    # Qdrant Vector Database (optional remote URL/API key; defaults to embedded local/in-memory)
    qdrant_url: str = Field(default="", alias="QDRANT_URL")
    qdrant_api_key: str = Field(default="", alias="QDRANT_API_KEY")
    qdrant_path: str = Field(default="", alias="QDRANT_PATH")

    # RAG Pipeline Configuration (Section 19)
    rag_chunk_size: int = Field(default=800, alias="RAG_CHUNK_SIZE")
    rag_chunk_overlap: int = Field(default=120, alias="RAG_CHUNK_OVERLAP")
    rag_min_chunk_size: int = Field(default=50, alias="RAG_MIN_CHUNK_SIZE")
    rag_max_chunk_size: int = Field(default=2000, alias="RAG_MAX_CHUNK_SIZE")
    rag_row_chunk_size: int = Field(default=100, alias="RAG_ROW_CHUNK_SIZE")
    rag_row_chunk_overlap: int = Field(default=10, alias="RAG_ROW_CHUNK_OVERLAP")
    rag_top_k: int = Field(default=5, alias="RAG_TOP_K")
    rag_score_threshold: float = Field(default=0.35, alias="RAG_SCORE_THRESHOLD")
    rag_index_rows: bool = Field(default=True, alias="RAG_INDEX_ROWS")

    # Dataset TTL in Redis (seconds). Default: 24 hours.
    dataset_ttl_seconds: int = Field(default=86400, alias="DATASET_TTL_SECONDS")
    chat_memory_ttl_seconds: int = Field(default=2592000, alias="CHAT_MEMORY_TTL_SECONDS", ge=60)
    chat_cache_ttl_seconds: int = Field(default=900, alias="CHAT_CACHE_TTL_SECONDS", ge=1)
    allow_legacy_datasets: bool = Field(default=False, alias="ALLOW_LEGACY_DATASETS")
    openrouter_fast_model: str = Field(default="nvidia/nemotron-3.5-lightning:free", alias="OPENROUTER_FAST_MODEL")
    openrouter_reasoning_model: str = Field(default="", alias="OPENROUTER_REASONING_MODEL")
    openrouter_fallback_model: str = Field(default="", alias="OPENROUTER_FALLBACK_MODEL")
    gemini_chat_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_CHAT_MODEL")
    chat_model_timeout_seconds: float = Field(default=4.0, alias="CHAT_MODEL_TIMEOUT_SECONDS", gt=0)
    redis_http_timeout_seconds: float = Field(default=2.0, alias="REDIS_HTTP_TIMEOUT_SECONDS", gt=0)
    structured_logs: bool = Field(default=False, alias="STRUCTURED_LOGS")

    @model_validator(mode="after")
    def validate_rag_settings(self):
        if self.rag_chunk_overlap >= self.rag_chunk_size:
            raise ValueError(f"RAG_CHUNK_OVERLAP ({self.rag_chunk_overlap}) must be strictly smaller than RAG_CHUNK_SIZE ({self.rag_chunk_size})")
        if self.rag_row_chunk_overlap >= self.rag_row_chunk_size:
            raise ValueError(f"RAG_ROW_CHUNK_OVERLAP ({self.rag_row_chunk_overlap}) must be strictly smaller than RAG_ROW_CHUNK_SIZE ({self.rag_row_chunk_size})")
        return self

    model_config = SettingsConfigDict(
        env_file=[".env", "../.env", "backend/.env", "frontend/.env"],
        populate_by_name=True,
        extra="ignore",
    )

    @property
    def cors_origin_list(self):
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def use_redis(self) -> bool:
        """Return True if Upstash Redis credentials are configured."""
        return bool(self.upstash_redis_rest_url and self.upstash_redis_rest_token)


settings = Settings()

# Only create local dirs when running in non-serverless mode (i.e. not on Vercel).
# On Vercel, /tmp is ephemeral but writable; we create dirs lazily in dataset_store.
if not os.environ.get("VERCEL"):
    os.makedirs(settings.storage_dir, exist_ok=True)
    os.makedirs(settings.reports_dir, exist_ok=True)
