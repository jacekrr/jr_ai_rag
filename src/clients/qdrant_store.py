"""Zapis fragmentów i wyszukiwanie najbliższych punktów w Qdrant."""

import logging
from collections.abc import Awaitable, Sequence
from typing import TypeVar

from qdrant_client import AsyncQdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
from qdrant_client.http.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from domain.exceptions import ConfigurationError, LlmTimeoutError, VectorStoreError
from domain.models import Chunk, RetrievedChunk

logger = logging.getLogger(__name__)
_T = TypeVar("_T")


class QdrantStore:
    """Kolekcja punktów. Rozmiar wektora bierzemy z pierwszego embeddingu, nie z konfiguracji."""

    def __init__(self, url: str, collection: str, timeout_s: float) -> None:
        self._collection = collection
        self._client = AsyncQdrantClient(url=url, timeout=max(1, int(timeout_s)))

    async def aclose(self) -> None:
        await self._client.close()

    async def healthy(self) -> bool:
        try:
            await self._client.get_collections()
        except (ResponseHandlingException, UnexpectedResponse, OSError):
            logger.warning("Qdrant nie odpowiada")
            return False
        return True

    async def replace_file(
        self,
        source_path: str,
        chunks: Sequence[Chunk],
        vectors: Sequence[Sequence[float]],
    ) -> None:
        if len(chunks) != len(vectors):
            raise VectorStoreError("Liczba wektorów nie zgadza się z liczbą fragmentów.")
        if not vectors:
            if await self._exists():
                await self._delete_source(source_path)
            return
        await self._ensure_collection(len(vectors[0]))
        await self._delete_source(source_path)
        points = [
            PointStruct(
                id=chunk.chunk_id, vector=list(vector), payload=chunk.model_dump(mode="json")
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        await self._run(self._client.upsert(collection_name=self._collection, points=points))

    async def search(
        self,
        vector: Sequence[float],
        top_k: int,
        system: str | None = None,
        doc_type: str | None = None,
    ) -> list[RetrievedChunk]:
        if not await self._exists():
            return []
        must: list[FieldCondition] = []
        if system:
            must.append(FieldCondition(key="system", match=MatchValue(value=system)))
        if doc_type:
            must.append(FieldCondition(key="doc_type", match=MatchValue(value=doc_type)))
        query_filter = Filter(must=must) if must else None
        found = await self._run(
            self._client.query_points(
                collection_name=self._collection,
                query=list(vector),
                query_filter=query_filter,
                limit=top_k,
                with_payload=True,
            )
        )
        hits: list[RetrievedChunk] = []
        for point in found.points:
            if not point.payload:
                continue
            chunk = Chunk.model_validate(point.payload)
            hits.append(RetrievedChunk(**chunk.model_dump(), score=point.score))
        return hits

    async def _ensure_collection(self, size: int) -> None:
        if not await self._exists():
            await self._run(
                self._client.create_collection(
                    collection_name=self._collection,
                    vectors_config=VectorParams(size=size, distance=Distance.COSINE),
                )
            )
            return
        current = await self._vector_size()
        if current != size:
            raise ConfigurationError(
                f"Kolekcja {self._collection} ma wektory o długości {current}, "
                f"a model zwrócił {size}. Użyj nowej QDRANT_COLLECTION."
            )

    async def _vector_size(self) -> int:
        info = await self._run(self._client.get_collection(self._collection))
        vectors = info.config.params.vectors
        if isinstance(vectors, dict):
            vectors = next(iter(vectors.values()))
        size = getattr(vectors, "size", None)
        if not isinstance(size, int):
            raise ConfigurationError(
                f"Nie rozpoznano rozmiaru wektora kolekcji {self._collection}."
            )
        return size

    async def _delete_source(self, source_path: str) -> None:
        selector = Filter(
            must=[FieldCondition(key="source_path", match=MatchValue(value=source_path))]
        )
        await self._run(
            self._client.delete(collection_name=self._collection, points_selector=selector)
        )

    async def _exists(self) -> bool:
        return await self._run(self._client.collection_exists(self._collection))

    async def _run(self, action: Awaitable[_T]) -> _T:
        try:
            return await action
        except (ResponseHandlingException, UnexpectedResponse, OSError) as exc:
            if _is_timeout(exc):
                raise LlmTimeoutError("Qdrant nie odpowiedział w czasie.") from exc
            raise VectorStoreError(str(exc)) from exc


def _is_timeout(exc: BaseException) -> bool:
    current: BaseException | None = exc
    while current is not None:
        if isinstance(current, TimeoutError) or current.__class__.__name__.endswith(
            "TimeoutException"
        ):
            return True
        current = current.__cause__
    return False
