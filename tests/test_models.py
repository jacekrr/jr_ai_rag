"""Walidacja kontraktów i ustawień."""

import pytest
from pydantic import ValidationError

from config import Settings
from domain.models import Answer


def test_empty_min_score_means_no_cutoff() -> None:
    settings = Settings(min_score="")
    assert settings.min_score is None


def test_overlap_must_be_shorter_than_window() -> None:
    with pytest.raises(ValidationError):
        Settings(chunk_size=10, chunk_overlap=10)


def test_confidence_has_three_labels() -> None:
    Answer(
        answer="tak",
        citations=[],
        insufficient_context=True,
        confidence="low",
        top_score=None,
    )
    with pytest.raises(ValidationError):
        Answer(
            answer="tak",
            citations=[],
            insufficient_context=False,
            confidence="certain",  # type: ignore[arg-type]
            top_score=None,
        )
