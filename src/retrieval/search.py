"""Pobranie top_k fragmentów, opcjonalnie ograniczonych metadanymi."""

from domain.exceptions import EmbeddingError
from domain.models import RetrievedChunk
from domain.protocols import Embedder, VectorStore


async def search(
    question: str,
    *,
    embedder: Embedder,
    store: VectorStore,
    top_k: int,
    system: str | None = None,
    doc_type: str | None = None,
) -> list[RetrievedChunk]:
    """Wynik podobieństwa nie jest prawdopodobieństwem. Próg jest w konfiguracji."""

    vectors = await embedder.embed([question])
    if len(vectors) != 1:
        raise EmbeddingError("Ollama zwróciła nieoczekiwaną liczbę wektorów dla pytania.")
    return await store.search(vectors[0], top_k, system, doc_type)
