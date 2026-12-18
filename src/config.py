"""Parametry z pliku .env. Nazwy modeli, progi i rozmiar fragmentu nie są wpisane w logikę."""

from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ustawienia procesu. Puste MIN_SCORE oznacza brak odcięcia po wyniku wyszukiwania."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    corpus_root: Path = Path("./data/sample_corpus")
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_llm_model: str = "llama3.1"
    ollama_embed_model: str = "nomic-embed-text"
    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_collection: str = "tech_docs"
    chunk_size: int = Field(default=1000, ge=1)
    chunk_overlap: int = Field(default=150, ge=0)
    top_k: int = Field(default=5, ge=1)
    temperature: float = Field(default=0, ge=0, le=2)
    request_timeout_s: float = Field(default=60, gt=0)
    embed_batch_size: int = Field(default=16, ge=1)
    max_context_chars: int = Field(default=6000, ge=1)
    excerpt_chars: int = Field(default=240, ge=1)
    min_score: float | None = None
    high_score: float = 0.75
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"

    @field_validator("min_score", mode="before")
    @classmethod
    def empty_score_is_none(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return None
        return value

    @model_validator(mode="after")
    def overlap_shorter_than_window(self) -> "Settings":
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP musi być mniejszy niż CHUNK_SIZE.")
        return self
