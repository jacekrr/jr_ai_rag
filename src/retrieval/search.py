"""Pobranie top_k fragmentów, opcjonalnie ograniczonych metadanymi."""

from collections.abc import Sequence

from domain.exceptions import EmbeddingError
from domain.models import RetrievedChunk
from domain.protocols import Embedder, VectorStore
from retrieval.words import stem_overlap

# Pula jest szersza niż top_k, bo sam cosinus potrafi ustawić właściwy akapit tuż za progiem.
_POOL_FACTOR = 4
# Mały dodatek, nie nowa skala. „baza” i „bazy” mają ten sam rdzeń,
# a same wyniki wektora bywają bardzo blisko siebie.
_STEM_BONUS = 0.05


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
    pool = await store.search(vectors[0], top_k * _POOL_FACTOR, system, doc_type)
    return prefer_shared_stems(question, pool, top_k)


def prefer_shared_stems(
    question: str,
    hits: Sequence[RetrievedChunk],
    top_k: int,
) -> list[RetrievedChunk]:
    """Wspólny rdzeń podnosi fragment. Zapisany score zostaje czystym wynikiem wektora."""

    ranked = sorted(
        hits,
        key=lambda hit: hit.score + _STEM_BONUS * stem_overlap(question, hit.text),
        reverse=True,
    )
    return ranked[:top_k]
