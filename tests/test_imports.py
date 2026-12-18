"""Szkielet da się zaimportować bez Ollama, Qdrant i kluczy."""

import api
import api.app
import api.deps
import api.routes
import cli
import clients
import clients.ollama
import clients.qdrant_store
import config
import domain
import domain.exceptions
import domain.models
import domain.protocols
import generation
import generation.answer
import generation.llm
import generation.prompts
import ingestion
import ingestion.chunking
import ingestion.loaders
import ingestion.pipeline
import logging_setup
import retrieval
import retrieval.search
import retrieval.words


def test_szkielet_ma_opis_roli() -> None:
    modules = (
        api,
        api.app,
        api.deps,
        api.routes,
        cli,
        clients,
        clients.ollama,
        clients.qdrant_store,
        config,
        domain,
        domain.exceptions,
        domain.models,
        domain.protocols,
        generation,
        generation.answer,
        generation.llm,
        generation.prompts,
        ingestion,
        ingestion.chunking,
        ingestion.loaders,
        ingestion.pipeline,
        logging_setup,
        retrieval,
        retrieval.search,
        retrieval.words,
    )
    assert all(module.__doc__ for module in modules)
