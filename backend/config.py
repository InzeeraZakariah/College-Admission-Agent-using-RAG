"""
config.py – Centralised settings loaded from backend/.env
Paths are anchored to this file, so it works from any working directory.
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # IBM watsonx.ai
    watsonx_api_key: str = ""
    watsonx_project_id: str = ""
    watsonx_url: str = "https://eu-de.ml.cloud.ibm.com"

    # Models (check the supported-models list in your watsonx region)
    granite_model_id: str = "ibm/granite-4-h-small"
    embedding_model: str = "all-MiniLM-L6-v2"

    # ChromaDB
    chroma_persist_dir: str = str(BASE_DIR / "chroma_db")
    chroma_collection_name: str = "college_admission_docs"

    # Data
    pdf_data_dir: str = str(BASE_DIR.parent / "data")

    # App
    app_env: str = "development"       # set to "production" when deploying
    log_level: str = "INFO"
    admin_key: str = ""                # protects POST /api/ingest
    cors_origins: str = "*"            # comma-separated list; tighten in production


@lru_cache()
def get_settings() -> Settings:
    return Settings()
