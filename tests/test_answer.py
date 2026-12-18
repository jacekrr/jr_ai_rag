"""Odpowiedź: brak wiedzy, złe numery źródeł i próg wyniku."""

import pytest

from domain.models import Chunk, LlmPayload, RetrievedChunk
from generation.answer import NO_BASIS, answer_from_payload, answer_question, citations_for
from tests.fakes import FakeChat, FakeEmbedder, MemoryStore


def _hit(text: str = "Postgres jest bazą", number: str = "1") -> RetrievedChunk:
    chunk = Chunk(
        chunk_id=number,
        source_path="architektura.md",
        section="Architektura",
        chunk_index=0,
        text=text,
    )
    return RetrievedChunk(**chunk.model_dump(), score=0.8)


def test_unknown_source_number_is_dropped() -> None:
    citations = citations_for([1, 9], [_hit()], excerpt_chars=20)
    assert len(citations) == 1
    assert citations[0].chunk_id == "1"


def test_insufficient_flag_clears_citations() -> None:
    payload = LlmPayload(answer="nie wiem", used_source_numbers=[1], insufficient_context=True)
    answer = answer_from_payload(
        payload, [_hit()], high_score=0.75, excerpt_chars=40, top_score=0.8
    )
    assert answer.insufficient_context is True
    assert answer.citations == []
    assert answer.confidence == "low"


def test_refusal_in_the_text_clears_citations() -> None:
    payload = LlmPayload(
        answer="Brak informacji o haśle.",
        used_source_numbers=[1],
        insufficient_context=False,
    )
    answer = answer_from_payload(
        payload, [_hit()], high_score=0.75, excerpt_chars=40, top_score=0.8
    )
    assert answer.insufficient_context is True
    assert answer.citations == []


def test_invented_word_is_rejected_even_when_the_topic_matches() -> None:
    payload = LlmPayload(
        answer="architektura to obiadek",
        used_source_numbers=[1],
        insufficient_context=False,
    )
    answer = answer_from_payload(
        payload,
        [_hit("Architektura Atlasa składa się z API i workera.")],
        high_score=0.75,
        excerpt_chars=40,
        top_score=0.82,
    )
    assert answer.insufficient_context is True
    assert answer.answer == NO_BASIS
    assert answer.citations == []
    assert answer.confidence == "low"
    assert answer.top_score == 0.82


def test_documented_answer_switch_keeps_text_outside_the_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("generation.answer.REQUIRE_DOCUMENTED_ANSWER", False)
    payload = LlmPayload(
        answer="architektura to obiadek",
        used_source_numbers=[1],
        insufficient_context=False,
    )
    answer = answer_from_payload(
        payload,
        [_hit("Architektura Atlasa składa się z API i workera.")],
        high_score=0.75,
        excerpt_chars=40,
        top_score=0.82,
    )
    assert answer.insufficient_context is False
    assert answer.answer == "architektura to obiadek"
    assert answer.citations[0].chunk_id == "1"


def test_one_extra_word_keeps_a_sentence_taken_from_the_source() -> None:
    source = "Atlas składa się z API, workera i bazy Postgres."
    payload = LlmPayload(
        answer="System składa się z API, workera i bazy Postgres.",
        used_source_numbers=[1],
        insufficient_context=False,
    )
    answer = answer_from_payload(
        payload, [_hit(source)], high_score=0.75, excerpt_chars=80, top_score=0.8
    )
    assert answer.insufficient_context is False
    assert answer.answer.startswith("System składa się")
    assert answer.citations[0].chunk_id == "1"


def test_word_from_an_uncited_chunk_does_not_count() -> None:
    payload = LlmPayload(answer="Postgres", used_source_numbers=[1], insufficient_context=False)
    answer = answer_from_payload(
        payload,
        [_hit("API i worker."), _hit("Baza to Postgres", number="2")],
        high_score=0.75,
        excerpt_chars=40,
        top_score=0.8,
    )
    assert answer.insufficient_context is True
    assert answer.citations == []


def test_high_confidence_needs_citation_and_score() -> None:
    payload = LlmPayload(answer="Postgres", used_source_numbers=[1], insufficient_context=False)
    answer = answer_from_payload(
        payload, [_hit()], high_score=0.75, excerpt_chars=40, top_score=0.8
    )
    assert answer.confidence == "high"
    weak = answer_from_payload(payload, [_hit()], high_score=0.75, excerpt_chars=40, top_score=0.2)
    assert weak.confidence == "medium"


@pytest.mark.asyncio
async def test_empty_retrieval_does_not_call_the_model() -> None:
    chat = FakeChat(boom=True)
    answer = await answer_question(
        "hasło",
        embedder=FakeEmbedder(),
        store=MemoryStore(),
        chat=chat,
        top_k=5,
        min_score=None,
        high_score=0.75,
        max_context_chars=1000,
        excerpt_chars=40,
    )
    assert answer.insufficient_context is True
    assert chat.calls == 0


@pytest.mark.asyncio
async def test_score_below_threshold_skips_the_model() -> None:
    store = MemoryStore()
    hit = _hit()
    store.points[hit.chunk_id] = hit
    chat = FakeChat(boom=True)
    answer = await answer_question(
        "baza",
        embedder=FakeEmbedder(),
        store=store,
        chat=chat,
        top_k=5,
        min_score=0.95,
        high_score=0.99,
        max_context_chars=1000,
        excerpt_chars=40,
    )
    assert answer.insufficient_context is True
    assert answer.top_score == 0.9
    assert chat.calls == 0
