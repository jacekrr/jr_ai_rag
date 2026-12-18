"""Uruchomienie zestawu pytań i zapis lokalnego raportu."""

import time
from pathlib import Path

from pydantic import BaseModel

from config import Settings
from domain.protocols import ChatModel, Embedder, VectorStore
from evals.scoring import facts_hit, flag_hit, load_questions, source_hit
from generation.answer import answer_question
from retrieval.search import search

QUESTIONS_PATH = Path(__file__).with_name("questions.yaml")
REPORT_PATH = Path(__file__).with_name("last_report.json")


class QuestionResult(BaseModel):
    id: str
    retrieval_hit: bool
    flag_hit: bool
    facts_hit: bool
    seconds: float


class EvalReport(BaseModel):
    questions: list[QuestionResult]
    retrieval_rate: float
    flag_rate: float
    facts_rate: float


async def run_evaluation(
    settings: Settings,
    embedder: Embedder,
    store: VectorStore,
    chat: ChatModel,
) -> EvalReport:
    """Mierzy trafienie źródeł i zgodność odpowiedzi. Jeden przebieg nie dostraja parametrów."""

    questions = load_questions(QUESTIONS_PATH)
    rows: list[QuestionResult] = []
    for item in questions:
        started = time.perf_counter()
        hits = await search(
            item.question,
            embedder=embedder,
            store=store,
            top_k=settings.top_k,
            system=None,
            doc_type=None,
        )
        answer = await answer_question(
            item.question,
            embedder=embedder,
            store=store,
            chat=chat,
            top_k=settings.top_k,
            min_score=settings.min_score,
            high_score=settings.high_score,
            max_context_chars=settings.max_context_chars,
            excerpt_chars=settings.excerpt_chars,
            hits=hits,
        )
        rows.append(
            QuestionResult(
                id=item.id,
                retrieval_hit=source_hit([hit.source_path for hit in hits], item.expected_sources),
                flag_hit=flag_hit(answer.insufficient_context, item.expect_insufficient),
                facts_hit=facts_hit(
                    answer.answer, item.expected_facts, answer.insufficient_context
                ),
                seconds=time.perf_counter() - started,
            )
        )
    report = EvalReport(
        questions=rows,
        retrieval_rate=_rate([row.retrieval_hit for row in rows]),
        flag_rate=_rate([row.flag_hit for row in rows]),
        facts_rate=_rate(
            [
                row.facts_hit
                for row, item in zip(rows, questions, strict=True)
                if item.expected_facts
            ]
        ),
    )
    REPORT_PATH.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return report


def format_report(report: EvalReport) -> str:
    lines = []
    for row in report.questions:
        lines.append(
            f"{row.id}: retrieval={row.retrieval_hit} flag={row.flag_hit} "
            f"facts={row.facts_hit} ({row.seconds:.1f}s)"
        )
    lines.append(
        "udział "
        f"retrieval={report.retrieval_rate:.0%} "
        f"flaga={report.flag_rate:.0%} "
        f"fakty={report.facts_rate:.0%}"
    )
    return "\n".join(lines)


def _rate(flags: list[bool]) -> float:
    if not flags:
        return 1.0
    return sum(1 for flag in flags if flag) / len(flags)
