"""Utworzenie aplikacji FastAPI i zamknięcie klientów przy wyłączeniu."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.deps import open_clients
from api.routes import install_handlers, router
from config import Settings
from domain.protocols import ChatModel, Embedder, VectorStore
from logging_setup import setup_logging


def create_app(
    settings: Settings | None = None,
    embedder: Embedder | None = None,
    store: VectorStore | None = None,
    chat: ChatModel | None = None,
) -> FastAPI:
    """Gdy test poda klientów, aplikacja nie łączy się z Ollama ani Qdrant."""

    app = FastAPI(title="Lokalny asystent wiedzy technicznej", lifespan=_lifespan)
    app.state.settings = settings or Settings()
    setup_logging(app.state.settings.log_level)
    if embedder is not None and store is not None and chat is not None:
        app.state.embedder = embedder
        app.state.store = store
        app.state.chat = chat
        app.state.ready = True
    install_handlers(app)
    app.include_router(router)
    return app


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    if getattr(app.state, "ready", False):
        yield
        return
    async with open_clients(app.state.settings) as clients:
        app.state.embedder = clients.ollama
        app.state.chat = clients.ollama
        app.state.store = clients.store
        yield


app = create_app()
