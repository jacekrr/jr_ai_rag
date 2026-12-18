"""Połączenie ustawień z klientami, przekazywane do endpointów."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from clients.ollama import OllamaClient
from clients.qdrant_store import QdrantStore
from config import Settings


@dataclass
class Clients:
    """Klienci jednego żądania albo jednej komendy konsoli."""

    settings: Settings
    ollama: OllamaClient
    store: QdrantStore


@asynccontextmanager
async def open_clients(settings: Settings) -> AsyncIterator[Clients]:
    """Otwiera połączenia i zamyka je nawet gdy dalszy kod rzuci wyjątek."""

    ollama = OllamaClient(
        base_url=settings.ollama_base_url,
        llm_model=settings.ollama_llm_model,
        embed_model=settings.ollama_embed_model,
        timeout_s=settings.request_timeout_s,
        temperature=settings.temperature,
    )
    store = QdrantStore(
        url=settings.qdrant_url,
        collection=settings.qdrant_collection,
        timeout_s=settings.request_timeout_s,
    )
    try:
        yield Clients(settings=settings, ollama=ollama, store=store)
    finally:
        await ollama.aclose()
        await store.aclose()
