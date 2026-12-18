"""Umowy współpracowników: embeddingi, baza wektorowa, model czatu.

Test podstawia prosty obiekt spełniający tę umowę i nie potrzebuje Ollama ani Qdrant.
"""

from collections.abc import Sequence
from typing import Protocol

from domain.models import Chunk, RetrievedChunk


class Embedder(Protocol):
    """Zamienia teksty na wektory. Ten sam model służy do indeksu i do pytania."""

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Zwraca po jednym wektorze na każdy tekst, w tej samej kolejności."""


class VectorStore(Protocol):
    """Baza fragmentów. Podmiana pliku usuwa jego stare punkty, potem zapisuje nowe."""

    async def replace_file(
        self,
        source_path: str,
        chunks: Sequence[Chunk],
        vectors: Sequence[Sequence[float]],
    ) -> None:
        """Zastępuje wszystkie punkty jednego pliku."""

    async def search(
        self,
        vector: Sequence[float],
        top_k: int,
        system: str | None = None,
        doc_type: str | None = None,
    ) -> list[RetrievedChunk]:
        """Zwraca najbliższe fragmenty, opcjonalnie ograniczone metadanymi."""


class ChatModel(Protocol):
    """Jedno wywołanie czatu. Zwraca tekst, zwykle JSON."""

    async def complete(self, system: str, user: str) -> str:
        """Wysyła instrukcję i pytanie, zwraca treść odpowiedzi modelu."""
