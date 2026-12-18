"""Kontrakty danych: dokument, fragment, cytowanie i odpowiedź."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PageText(BaseModel):
    """Jedna strona PDF. Markdown i TXT nie używają tego modelu."""

    number: int
    text: str


class Document(BaseModel):
    """Dokument po odczycie pliku, jeszcze przed pocięciem."""

    source_path: str
    text: str
    system: str = ""
    doc_type: str = ""
    doc_date: date | None = None
    pages: list[PageText] = Field(default_factory=list)


class Chunk(BaseModel):
    """Fragment gotowy do embeddingu. Identyfikator jest stabilny między indeksowaniami."""

    chunk_id: str
    source_path: str
    system: str = ""
    doc_type: str = ""
    doc_date: date | None = None
    section: str | None = None
    page: int | None = None
    chunk_index: int
    text: str


class RetrievedChunk(Chunk):
    """Fragment zwrócony z bazy wraz z wynikiem podobieństwa."""

    score: float


class Citation(BaseModel):
    """Źródło pokazane użytkownikowi. Pochodzi z fragmentu faktycznie pobranego z bazy."""

    chunk_id: str
    source_path: str
    section: str | None = None
    page: int | None = None
    excerpt: str


class Answer(BaseModel):
    """Odpowiedź asystenta. Pewność jest etykietą heurystyki, nie prawdopodobieństwem."""

    answer: str
    citations: list[Citation]
    insufficient_context: bool
    confidence: Literal["low", "medium", "high"]
    top_score: float | None = None


class LlmPayload(BaseModel):
    """Surowy JSON modelu, zanim numery źródeł staną się cytowaniami."""

    model_config = ConfigDict(extra="ignore")

    answer: str
    used_source_numbers: list[int]
    insufficient_context: bool


class SkippedFile(BaseModel):
    """Plik pominięty przy indeksowaniu, z powodem czytelnym dla człowieka."""

    path: str
    reason: str


class IngestResult(BaseModel):
    """Podsumowanie jednego przebiegu indeksowania."""

    files: int
    chunks: int
    skipped: list[SkippedFile]
