"""Złożenie kroków indeksowania: odczyt, podział, wektory, zapis."""

import asyncio
import logging
from pathlib import Path

from domain.exceptions import CorpusAccessError, DocumentParseError, EmbeddingError
from domain.models import IngestResult, SkippedFile
from domain.protocols import Embedder, VectorStore
from ingestion.chunking import chunk_document
from ingestion.loaders import SUPPORTED_SUFFIXES, load_document

logger = logging.getLogger(__name__)


def resolve_corpus_path(root: Path, raw: str) -> Path:
    """Rozwiązuje ścieżkę i odrzuca wszystko poza katalogiem korpusu."""

    base = root.expanduser().resolve()
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = base / candidate
    resolved = candidate.resolve()
    if not resolved.is_relative_to(base):
        raise CorpusAccessError(f"Ścieżka jest poza korpusem: {raw}")
    return resolved


def relative_source(root: Path, path: Path) -> str:
    """Ścieżka zapisywana w bazie, ze zwykłymi ukośnikami."""

    return path.resolve().relative_to(root.expanduser().resolve()).as_posix()


async def ingest_paths(
    raw_paths: list[str],
    *,
    corpus_root: Path,
    embedder: Embedder,
    store: VectorStore,
    chunk_size: int,
    chunk_overlap: int,
    batch_size: int,
    system: str = "",
    doc_type: str = "",
) -> IngestResult:
    """Indeksuje pliki albo katalogi. Jeden uszkodzony plik nie przerywa reszty."""

    files_done = 0
    chunks_done = 0
    skipped: list[SkippedFile] = []
    for raw in raw_paths:
        resolved = resolve_corpus_path(corpus_root, raw)
        if not resolved.exists():
            raise FileNotFoundError(f"Nie znaleziono pliku: {raw}")
        targets = _files_under(resolved)
        for path in targets:
            source = relative_source(corpus_root, path)
            if path.suffix.lower() not in SUPPORTED_SUFFIXES:
                _skip(skipped, source, f"nieobsługiwane rozszerzenie {path.suffix}")
                continue
            try:
                document = await asyncio.to_thread(load_document, path, source, system, doc_type)
            except DocumentParseError as exc:
                _skip(skipped, source, str(exc))
                continue
            chunks = chunk_document(
                document,
                size=chunk_size,
                overlap=chunk_overlap,
                markdown=path.suffix.lower() == ".md",
            )
            vectors = await _embed([chunk.text for chunk in chunks], embedder, batch_size)
            await store.replace_file(source, chunks, vectors)
            files_done += 1
            chunks_done += len(chunks)
    return IngestResult(files=files_done, chunks=chunks_done, skipped=skipped)


async def _embed(
    texts: list[str],
    embedder: Embedder,
    batch_size: int,
) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        got = await embedder.embed(batch)
        if len(got) != len(batch):
            raise EmbeddingError("Liczba embeddingów nie zgadza się z liczbą fragmentów.")
        vectors.extend(got)
    return vectors


def _files_under(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    return sorted(
        item for item in path.rglob("*") if item.is_file() and not item.name.startswith(".")
    )


def _skip(skipped: list[SkippedFile], path: str, reason: str) -> None:
    logger.warning("Pominięto %s: %s", path, reason)
    skipped.append(SkippedFile(path=path, reason=reason))
