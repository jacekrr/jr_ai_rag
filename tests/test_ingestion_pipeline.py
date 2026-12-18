"""Indeksowanie na podręcznej bazie: drugi przebieg nie dubluje punktów."""

import pytest

from domain.exceptions import CorpusAccessError
from ingestion.pipeline import ingest_paths, resolve_corpus_path
from tests.fakes import FakeEmbedder, MemoryStore


@pytest.mark.asyncio
async def test_reindex_replaces_old_chunks(tmp_path) -> None:
    path = tmp_path / "notatka.txt"
    path.write_text("pierwsza tresc dokumentu", encoding="utf-8")
    store = MemoryStore()
    embedder = FakeEmbedder()
    common = dict(
        corpus_root=tmp_path,
        embedder=embedder,
        store=store,
        chunk_size=1000,
        chunk_overlap=0,
        batch_size=8,
    )
    await ingest_paths(["notatka.txt"], **common)
    assert len(store.points) == 1
    first_id = next(iter(store.points))
    await ingest_paths(["notatka.txt"], **common)
    assert list(store.points) == [first_id]
    path.write_text("druga tresc dokumentu", encoding="utf-8")
    await ingest_paths(["notatka.txt"], **common)
    assert len(store.points) == 1
    assert first_id not in store.points


def test_path_outside_corpus_is_rejected(tmp_path) -> None:
    with pytest.raises(CorpusAccessError):
        resolve_corpus_path(tmp_path, "../sekret.txt")
