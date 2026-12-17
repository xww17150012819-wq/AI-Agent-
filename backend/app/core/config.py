from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "企业知识中台"
    api_prefix: str = "/api/v1"
    environment: str = "development"
    secret_key: str = "change-me-before-production"
    access_token_minutes: int = 30
    database_url: str = "sqlite:///./data/knowledge.db"
    file_storage_path: str = "./data/files"
    max_upload_mb: int = 100
    ocr_enabled: bool = True
    ocr_render_dpi: int = 180
    ocr_min_text_chars: int = 20
    object_store: Literal["filesystem", "minio"] = "filesystem"
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "knowledge-documents"
    minio_secure: bool = False

    search_backend: Literal["local", "elasticsearch", "chroma"] = "local"
    elasticsearch_url: str = "http://localhost:9200"
    elasticsearch_index: str = "kh_chunks_current"
    redis_url: str = "redis://localhost:6379/0"
    task_mode: Literal["local", "celery"] = "local"

    graph_backend: Literal["local", "neo4j"] = "local"
    neo4j_uri: str = "http://localhost:7474"
    neo4j_username: str = "neo4j"
    neo4j_password: str = ""
    neo4j_database: str = "neo4j"

    model_runtime: Literal["harness", "direct"] = "harness"
    llm_provider: str = "local-openai"
    llm_base_url: str = "http://192.168.3.10:18000/v1"
    llm_api_key: str = ""
    llm_model: str = "qwen4-35b-a3b"
    embedding_base_url: str = "http://192.168.3.10:11434/v1"
    embedding_api_key: str = ""
    embedding_model: str = "qwen3-embedding:8b"
    embedding_dimensions: int = 4096
    model_timeout_seconds: int = 120
    model_enabled: bool = False
    harness_dsh_home: str = "./data/deepseek-harness"
    harness_workspace: str = "./data/harness-workspace"
    harness_runtime_home: str = "./data/harness-runtime-home"
    harness_profile: str = "sdk"
    harness_max_tokens: int = 8192
    harness_stream_chunk_size: int = 24

    model_config = SettingsConfigDict(env_file=".env", env_prefix="KH_", extra="ignore")

    def ensure_directories(self) -> None:
        Path(self.file_storage_path).mkdir(parents=True, exist_ok=True)
        if self.database_url.startswith("sqlite"):
            db_path = self.database_url.rsplit("///", 1)[-1]
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        Path(self.harness_dsh_home).mkdir(parents=True, exist_ok=True)
        Path(self.harness_workspace).mkdir(parents=True, exist_ok=True)
        Path(self.harness_runtime_home).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
