"""Centralized environment-backed application settings."""

import os
from pathlib import Path

from dotenv import load_dotenv


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes", "on"}


class Settings:
    """Read application configuration once from the process environment."""

    version = "1.0.0-rc.1"

    def __init__(self) -> None:
        load_dotenv(os.getenv("SAGE_ENV_FILE", str(Path(__file__).resolve().parents[3] / ".env")))

        self.debug = _bool("DEBUG", False)
        self.cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
        self.data_dir = Path(os.getenv("SAGE_DATA_DIR", "/var/lib/sage"))
        self.mcp_data_dir = self.data_dir / "mcp"

        database_url = os.getenv("DATABASE_URL")
        if database_url:
            self.database_url = database_url.replace("postgresql+asyncpg://", "postgresql://")
        else:
            user = os.getenv("POSTGRES_USER", "postgres")
            password = os.getenv("POSTGRES_PASSWORD", "your_password")
            host = os.getenv("POSTGRES_HOST", "127.0.0.1")
            port = os.getenv("POSTGRES_PORT", "5432")
            database = os.getenv("POSTGRES_DB", "chat_agent_db")
            self.database_url = f"postgresql://{user}:{password}@{host}:{port}/{database}"
        self.db_pool_min_size = int(os.getenv("DB_POOL_MIN_SIZE", "1"))
        self.db_pool_max_size = int(os.getenv("DB_POOL_MAX_SIZE", "10"))

        self.jwt_secret_key = os.getenv("JWT_SECRET_KEY", "")
        self.jwt_algorithm = os.getenv("JWT_ALGORITHM", "HS256")
        self.jwt_access_token_minutes = int(os.getenv("JWT_ACCESS_TOKEN_MINUTES", "15"))
        self.jwt_refresh_token_days = int(os.getenv("JWT_REFRESH_TOKEN_DAYS", "30"))

        self.openai_base_url = os.getenv("OPENAI_BASE_URL")
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        self.model_id = os.getenv("MODEL_ID")
        self.chat_model = os.getenv("CHAT_MODEL", "deepseek-chat")
        self.vlm_model_id = os.getenv("VLM_MODEL_ID")
        self.vlm_base_url = os.getenv("VLM_BASE_URL")
        self.vlm_api_key = os.getenv("VLM_API_KEY")

        self.embedding_base_url = os.getenv("EMBEDDING_BASE_URL")
        self.embedding_api_key = os.getenv("EMBEDDING_API_KEY")
        self.embedding_model_id = os.getenv("EMBEDDING_MODEL") or os.getenv(
            "EMBEDDING_MODEL_ID", "GLM-Embedding-3"
        )
        self.embedding_dims = int(os.getenv("EMBEDDING_DIMS", "1024"))
        self.rag_batch_size = int(os.getenv("RAG_BATCH_SIZE", "100"))
        self.rag_parent_chunk_size = int(os.getenv("RAG_PARENT_CHUNK_SIZE", "2000"))
        self.rag_child_chunk_size = int(os.getenv("RAG_CHILD_CHUNK_SIZE", "600"))
        self.rag_child_chunk_overlap = int(os.getenv("RAG_CHILD_CHUNK_OVERLAP", "80"))
        self.rag_vector_weight = float(os.getenv("RAG_VECTOR_WEIGHT", "0.5"))
        self.rag_fulltext_weight = float(os.getenv("RAG_FULLTEXT_WEIGHT", "0.5"))
        self.rag_rrf_k = int(os.getenv("RAG_RRF_K", "60"))
        self.rag_top_k = int(os.getenv("RAG_TOP_K", "10"))
        self.rag_max_candidates = int(os.getenv("RAG_MAX_CANDIDATES", "100"))
        self.rag_worker_id = os.getenv("RAG_WORKER_ID", "sage-worker-1")
        self.rag_worker_poll_seconds = int(os.getenv("RAG_WORKER_POLL_SECONDS", "2"))
        self.rag_job_lock_seconds = int(os.getenv("RAG_JOB_LOCK_SECONDS", "300"))
        self.rag_job_max_attempts = int(os.getenv("RAG_JOB_MAX_ATTEMPTS", "3"))

        self.cos_secret_id = os.getenv("COS_SECRET_ID")
        self.cos_secret_key = os.getenv("COS_SECRET_KEY")
        self.cos_region = os.getenv("COS_REGION")
        self.cos_bucket = os.getenv("COS_BUCKET_NAME") or os.getenv("COS_BUCKET")
        self.cos_rag_prefix = os.getenv("COS_RAG_PREFIX", "rag")

        self.rate_limit_max_requests = int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "100"))
        self.rate_limit_window_seconds = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
        self.log_requests = _bool("LOG_REQUESTS", True)
        self.jieba_parallel = int(os.getenv("JIEBA_PARALLEL", "0"))
        self.jieba_dict_path = os.getenv("JIEBA_DICT_PATH")
        self.mcp_admin_password = os.getenv("MCP_ADMIN_PASSWORD")
        # Public URL the Sage MCP Server is reachable at, exposed to
        # external agents via ``GET /api/v1/sage-mcp/config``. When empty
        # (e.g. local dev), the endpoint returns ``mcp_url_configured=false``
        # and a fallback derived from the request Host header.
        self.mcp_public_url = os.getenv("MCP_PUBLIC_URL", "").rstrip("/")


settings = Settings()
