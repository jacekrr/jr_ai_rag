"""API na podręcznych klientach: puste pytanie, zdrowie, brak pliku."""

from fastapi.testclient import TestClient

from api.app import create_app
from config import Settings
from domain.models import Chunk
from tests.fakes import FakeChat, FakeEmbedder, MemoryStore


def _client(tmp_path, *, embedder=None, chat=None, store=None):
    settings = Settings(corpus_root=tmp_path, min_score=None, chunk_overlap=0)
    app = create_app(
        settings,
        embedder or FakeEmbedder(),
        store or MemoryStore(),
        chat or FakeChat(),
    )
    return TestClient(app)


def test_blank_question_is_rejected(tmp_path) -> None:
    with _client(tmp_path) as client:
        response = client.post("/query", json={"question": "   "})
    assert response.status_code == 422


def test_health_reports_each_dependency(tmp_path) -> None:
    with _client(tmp_path) as client:
        ok = client.get("/health")
    assert ok.status_code == 200
    assert ok.json()["ollama"] == "ok"
    with _client(tmp_path, embedder=FakeEmbedder(healthy=False)) as client:
        down = client.get("/health")
    assert down.status_code == 503
    assert down.json()["status"] == "unavailable"


def test_query_without_hits_does_not_invent(tmp_path) -> None:
    chat = FakeChat(boom=True)
    with _client(tmp_path, chat=chat) as client:
        response = client.post("/query", json={"question": "jakie jest hasło"})
    assert response.status_code == 200
    assert response.json()["insufficient_context"] is True
    assert chat.calls == 0


def test_query_cites_the_retrieved_chunk(tmp_path) -> None:
    store = MemoryStore()
    chunk = Chunk(chunk_id="abc", source_path="architektura.md", chunk_index=0, text="Postgres")
    store.points[chunk.chunk_id] = chunk
    chat = FakeChat(
        '{"answer": "Postgres", "used_source_numbers": [1], "insufficient_context": false}'
    )
    with _client(tmp_path, store=store, chat=chat) as client:
        response = client.post("/query", json={"question": "jaka baza"})
    body = response.json()
    assert response.status_code == 200
    assert body["citations"][0]["chunk_id"] == "abc"
    assert body["confidence"] == "high"


def test_ingest_missing_and_escaping_paths(tmp_path) -> None:
    note = tmp_path / "note.md"
    note.write_text("# Tytul\n\nTresc notatki\n", encoding="utf-8")
    with _client(tmp_path) as client:
        indexed = client.post("/ingest", json={"paths": ["note.md"], "system": "Atlas"})
        missing = client.post("/ingest", json={"paths": ["brak.md"]})
        escaped = client.post("/ingest", json={"paths": ["../sekret.txt"]})
    assert indexed.status_code == 200
    assert indexed.json()["files"] == 1
    assert missing.status_code == 404
    assert escaped.status_code == 400
