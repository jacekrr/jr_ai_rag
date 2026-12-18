"""Endpointy /health, /ingest i /query."""

from typing import Literal

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from domain.exceptions import (
    AppError,
    ConfigurationError,
    CorpusAccessError,
    DocumentParseError,
    EmbeddingError,
    LlmError,
    LlmTimeoutError,
    ResponseValidationError,
    VectorStoreError,
)
from domain.models import Answer, IngestResult
from generation.answer import answer_question
from ingestion.pipeline import ingest_paths

router = APIRouter()


class HealthResponse(BaseModel):
    status: Literal["ok", "unavailable"]
    ollama: Literal["ok", "unavailable"]
    qdrant: Literal["ok", "unavailable"]


class IngestRequest(BaseModel):
    paths: list[str] = Field(min_length=1)
    system: str = ""
    doc_type: str = ""


class QueryRequest(BaseModel):
    question: str
    system: str | None = None
    doc_type: str | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Pytanie jest puste.")
        return stripped


def status_for(exc: AppError) -> int:
    """Mapuje błąd domenowy na kod HTTP."""

    if isinstance(exc, LlmTimeoutError):
        return 504
    if isinstance(exc, CorpusAccessError):
        return 400
    if isinstance(exc, DocumentParseError):
        return 422
    if isinstance(exc, (EmbeddingError, VectorStoreError, LlmError, ResponseValidationError)):
        return 502
    if isinstance(exc, ConfigurationError):
        return 500
    return 500


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=status_for(exc), content={"detail": str(exc)})

    @app.exception_handler(FileNotFoundError)
    async def handle_missing(_request: Request, exc: FileNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> JSONResponse:
    ollama_ok = await request.app.state.embedder.healthy()
    qdrant_ok = await request.app.state.store.healthy()
    body = HealthResponse(
        status="ok" if ollama_ok and qdrant_ok else "unavailable",
        ollama="ok" if ollama_ok else "unavailable",
        qdrant="ok" if qdrant_ok else "unavailable",
    )
    code = 200 if body.status == "ok" else 503
    return JSONResponse(status_code=code, content=body.model_dump())


@router.post("/ingest", response_model=IngestResult)
async def ingest(body: IngestRequest, request: Request) -> IngestResult:
    settings = request.app.state.settings
    return await ingest_paths(
        body.paths,
        corpus_root=settings.corpus_root,
        embedder=request.app.state.embedder,
        store=request.app.state.store,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        batch_size=settings.embed_batch_size,
        system=body.system,
        doc_type=body.doc_type,
    )


@router.post("/query", response_model=Answer)
async def query(body: QueryRequest, request: Request) -> Answer:
    settings = request.app.state.settings
    return await answer_question(
        body.question,
        embedder=request.app.state.embedder,
        store=request.app.state.store,
        chat=request.app.state.chat,
        top_k=body.top_k or settings.top_k,
        min_score=settings.min_score,
        high_score=settings.high_score,
        max_context_chars=settings.max_context_chars,
        excerpt_chars=settings.excerpt_chars,
        system=body.system,
        doc_type=body.doc_type,
    )
