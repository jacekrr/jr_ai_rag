"""Podstawieni współpracownicy. Test nie otwiera sieci."""

from collections.abc import Sequence

from domain.models import Chunk, RetrievedChunk


class FakeEmbedder:
    def __init__(self, healthy: bool = True) -> None:
        self._healthy = healthy
        self.calls: list[list[str]] = []

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [[float(len(text)), 0.0] for text in texts]

    async def healthy(self) -> bool:
        return self._healthy


class FakeChat:
    def __init__(self, content: str | None = None, *, boom: bool = False) -> None:
        default = (
            '{"answer": "z dokumentacji", "used_source_numbers": [1], '
            '"insufficient_context": false}'
        )
        self.content = content or default
        self.boom = boom
        self.calls = 0

    async def complete(self, system: str, user: str) -> str:
        self.calls += 1
        if self.boom:
            raise AssertionError("model nie powinien być wołany")
        return self.content


class MemoryStore:
    def __init__(self) -> None:
        self.points: dict[str, Chunk] = {}
        self._healthy = True

    async def replace_file(
        self,
        source_path: str,
        chunks: Sequence[Chunk],
        vectors: Sequence[Sequence[float]],
    ) -> None:
        self.points = {
            key: chunk for key, chunk in self.points.items() if chunk.source_path != source_path
        }
        for chunk, _vector in zip(chunks, vectors, strict=True):
            self.points[chunk.chunk_id] = chunk

    async def search(
        self,
        vector: Sequence[float],
        top_k: int,
        system: str | None = None,
        doc_type: str | None = None,
    ) -> list[RetrievedChunk]:
        hits: list[RetrievedChunk] = []
        for chunk in self.points.values():
            if system and chunk.system != system:
                continue
            if doc_type and chunk.doc_type != doc_type:
                continue
            data = chunk.model_dump()
            data.pop("score", None)
            hits.append(RetrievedChunk(**data, score=0.9))
        return hits[:top_k]

    async def healthy(self) -> bool:
        return self._healthy
