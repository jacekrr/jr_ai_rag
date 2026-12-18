"""Wyszukiwanie: wspólny rdzeń słowa podnosi bliski fragment."""

import pytest

from domain.models import Chunk, RetrievedChunk
from retrieval.search import prefer_shared_stems, search
from tests.fakes import FakeEmbedder


def _hit(text: str, chunk_id: str, score: float) -> RetrievedChunk:
    chunk = Chunk(chunk_id=chunk_id, source_path="a.md", chunk_index=0, text=text)
    return RetrievedChunk(**chunk.model_dump(), score=score)


def test_shared_stem_lifts_a_close_chunk_without_changing_its_score() -> None:
    database = _hit("Atlas składa się z API, workera i bazy Postgres.", "db", 0.62)
    other = _hit("Logi w formacie JSON na stdout.", "logs", 0.66)
    ranked = prefer_shared_stems("Jaka jest baza danych w systemie?", [other, database], top_k=1)
    assert ranked[0].chunk_id == "db"
    assert ranked[0].score == 0.62


class _RecordingStore:
    def __init__(self) -> None:
        self.limits: list[int] = []

    async def search(self, vector, top_k, system=None, doc_type=None):
        self.limits.append(top_k)
        return []


@pytest.mark.asyncio
async def test_search_asks_for_a_wider_pool() -> None:
    store = _RecordingStore()
    found = await search("pytanie", embedder=FakeEmbedder(), store=store, top_k=5)
    assert found == []
    assert store.limits == [20]
