"""Konsola: indeksowanie, pytanie, ewaluacja i uruchomienie serwera."""

import argparse
import asyncio
import logging
import sys

import uvicorn

from api.deps import open_clients
from config import Settings
from domain.exceptions import AppError
from domain.models import Answer
from generation.answer import answer_question
from ingestion.pipeline import ingest_paths
from logging_setup import setup_logging

logger = logging.getLogger("cli")


def main() -> None:
    # Konsola Windows często nie jest UTF-8. Bez tego polskie znaki wywracają print.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        prog="jr-rag", description="Lokalny asystent wiedzy technicznej."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    ingest = commands.add_parser("ingest", help="Indeksuje plik albo katalog.")
    ingest.add_argument("path")
    ingest.add_argument("--system", default="")
    ingest.add_argument("--doc-type", default="")

    query = commands.add_parser("query", help="Odpowiada na pytanie.")
    query.add_argument("question")
    query.add_argument("--system", default=None)
    query.add_argument("--doc-type", default=None)

    commands.add_parser("eval", help="Uruchamia zestaw pytań testowych.")
    commands.add_parser("serve", help="Uruchamia API HTTP.")
    args = parser.parse_args()
    settings = Settings()
    setup_logging(settings.log_level)
    try:
        if args.command == "serve":
            uvicorn.run("api.app:app", host=settings.api_host, port=settings.api_port)
            return
        asyncio.run(_run(args, settings))
    except (AppError, FileNotFoundError) as exc:
        logger.error("%s", exc)
        raise SystemExit(1) from exc


async def _run(args: argparse.Namespace, settings: Settings) -> None:
    async with open_clients(settings) as clients:
        if args.command == "ingest":
            result = await ingest_paths(
                [args.path],
                corpus_root=settings.corpus_root,
                embedder=clients.ollama,
                store=clients.store,
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
                batch_size=settings.embed_batch_size,
                system=args.system,
                doc_type=args.doc_type,
            )
            print(
                f"plików: {result.files}, fragmentów: {result.chunks}, "
                f"pominiętych: {len(result.skipped)}"
            )
            for skipped in result.skipped:
                print(f"pominięto {skipped.path}: {skipped.reason}")
            return
        if args.command == "query":
            answer = await answer_question(
                args.question,
                embedder=clients.ollama,
                store=clients.store,
                chat=clients.ollama,
                top_k=settings.top_k,
                min_score=settings.min_score,
                high_score=settings.high_score,
                max_context_chars=settings.max_context_chars,
                excerpt_chars=settings.excerpt_chars,
                system=args.system,
                doc_type=args.doc_type,
            )
            print(_format_answer(answer))
            return
        if args.command == "eval":
            from evals.run_eval import format_report, run_evaluation

            report = await run_evaluation(settings, clients.ollama, clients.store, clients.ollama)
            print(format_report(report))


def _format_answer(answer: Answer) -> str:
    lines = [
        answer.answer,
        (
            f"insufficient_context={answer.insufficient_context} "
            f"confidence={answer.confidence} top_score={answer.top_score}"
        ),
    ]
    for citation in answer.citations:
        place = citation.section or ""
        if citation.page is not None:
            place = f"{place} strona {citation.page}".strip()
        lines.append(f"- {citation.source_path} {place} {citation.chunk_id}".strip())
    return "\n".join(lines)
