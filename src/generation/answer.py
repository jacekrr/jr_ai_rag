"""Złożenie odpowiedzi. Cytowanie wskazuje fragment faktycznie pobrany z bazy."""

import logging
from collections.abc import Sequence
from typing import Literal

from domain.models import Answer, Citation, LlmPayload, RetrievedChunk
from domain.protocols import ChatModel, Embedder, VectorStore
from generation.llm import complete_json
from generation.prompts import build_user_prompt
from retrieval.search import search
from retrieval.words import content_words

logger = logging.getLogger(__name__)

NO_BASIS = "W dokumentacji nie znaleziono podstawy do odpowiedzi."

# Trzy czwarte słów treści musi stać w cytacie. Jedno dodatkowe słowo w zdaniu
# przepisanym ze źródła nie kasuje odpowiedzi. Krótka odpowiedź oparta na słowie
# spoza dokumentacji, na przykład „obiadek”, nadal odpada.
_GROUNDED_SHARE = 0.75

# Jedna zmiana tej stałej na False wyłącza sprawdzanie słów.
# Model może wtedy oddać zdanie ze swojej wiedzy, a kod go nie podmienia.
REQUIRE_DOCUMENTED_ANSWER = True


async def answer_question(
    question: str,
    *,
    embedder: Embedder,
    store: VectorStore,
    chat: ChatModel,
    top_k: int,
    min_score: float | None,
    high_score: float,
    max_context_chars: int,
    excerpt_chars: int,
    system: str | None = None,
    doc_type: str | None = None,
    hits: list[RetrievedChunk] | None = None,
) -> Answer:
    """Gdy wyszukiwanie nic nie da, model nie jest wołany."""

    found = (
        hits
        if hits is not None
        else await search(
            question,
            embedder=embedder,
            store=store,
            top_k=top_k,
            system=system,
            doc_type=doc_type,
        )
    )
    top_score = max((hit.score for hit in found), default=None)
    if not found or (min_score is not None and top_score is not None and top_score < min_score):
        return _unknown(top_score)
    limited = limit_hits(found, max_context_chars)
    if not limited:
        return _unknown(top_score)
    payload = await complete_json(chat, build_user_prompt(question, limited))
    return answer_from_payload(payload, limited, high_score, excerpt_chars, top_score)


def limit_hits(hits: Sequence[RetrievedChunk], max_chars: int) -> list[RetrievedChunk]:
    """Zostawia najsilniejsze trafienia, aż skończy się budżet znaków."""

    chosen: list[RetrievedChunk] = []
    used = 0
    for hit in hits:
        room = max_chars - used
        if room <= 0:
            break
        if len(hit.text) <= room:
            chosen.append(hit)
            used += len(hit.text)
            continue
        chosen.append(hit.model_copy(update={"text": hit.text[:room]}))
        used = max_chars
        break
    if len(chosen) < len(hits):
        logger.info("Przycięto kontekst do %s znaków.", max_chars)
    return chosen


def answer_from_payload(
    payload: LlmPayload,
    hits: Sequence[RetrievedChunk],
    high_score: float,
    excerpt_chars: int,
    top_score: float | None,
) -> Answer:
    """Numery spoza listy fragmentów są ignorowane. Brak wiedzy czyści cytowania."""

    # Model czasem pisze „brak informacji”, a mimo to podaje numery źródeł.
    if payload.insufficient_context or _admits_gap(payload.answer):
        text = payload.answer.strip() or NO_BASIS
        return Answer(
            answer=text,
            citations=[],
            insufficient_context=True,
            confidence="low",
            top_score=top_score,
        )
    # Wynik wyszukiwania mówi, że temat jest podobny. Przy włączonej stałej
    # większość słów odpowiedzi musi stać w cytacie.
    if REQUIRE_DOCUMENTED_ANSWER and not _grounded_in_citations(
        payload.answer, payload.used_source_numbers, hits
    ):
        return _unknown(top_score)
    citations = citations_for(payload.used_source_numbers, hits, excerpt_chars)
    confidence: Literal["low", "medium", "high"] = "medium"
    if citations and top_score is not None and top_score >= high_score:
        confidence = "high"
    return Answer(
        answer=payload.answer.strip(),
        citations=citations,
        insufficient_context=False,
        confidence=confidence,
        top_score=top_score,
    )


def citations_for(
    numbers: Sequence[int],
    hits: Sequence[RetrievedChunk],
    excerpt_chars: int,
) -> list[Citation]:
    seen: set[int] = set()
    citations: list[Citation] = []
    for number in numbers:
        if number in seen or number < 1 or number > len(hits):
            continue
        seen.add(number)
        hit = hits[number - 1]
        citations.append(
            Citation(
                chunk_id=hit.chunk_id,
                source_path=hit.source_path,
                section=hit.section,
                page=hit.page,
                excerpt=hit.text[:excerpt_chars],
            )
        )
    return citations


def _grounded_in_citations(
    answer: str,
    numbers: Sequence[int],
    hits: Sequence[RetrievedChunk],
) -> bool:
    """Większość słów treści ma wystąpić w cytowanym fragmencie, w tej samej formie."""

    words = list(dict.fromkeys(content_words(answer)))
    if not words:
        return False
    source_words = set(content_words(_cited_text(numbers, hits)))
    missing = [word for word in words if word not in source_words]
    if len(words) - len(missing) >= _GROUNDED_SHARE * len(words):
        return True
    logger.info(
        "Odrzucono odpowiedź. Tych słów nie ma w cytowanych fragmentach: %s",
        ", ".join(missing),
    )
    return False


def _cited_text(numbers: Sequence[int], hits: Sequence[RetrievedChunk]) -> str:
    parts: list[str] = []
    seen: set[int] = set()
    for number in numbers:
        if number in seen or number < 1 or number > len(hits):
            continue
        seen.add(number)
        parts.append(hits[number - 1].text)
    return "\n".join(parts)


def _admits_gap(text: str) -> bool:
    folded = text.casefold()
    phrases = ("brak informacji", "brak podstaw", "nie ma w dokumentacji", "nie znaleziono")
    return any(phrase in folded for phrase in phrases)


def _unknown(top_score: float | None) -> Answer:
    return Answer(
        answer=NO_BASIS,
        citations=[],
        insufficient_context=True,
        confidence="low",
        top_score=top_score,
    )
