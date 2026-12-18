"""Czyste funkcje metryk. Nie wołają modelu ani bazy."""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class EvalQuestion(BaseModel):
    """Jedno pytanie testowe. Fakty są podciągami, nie oceną drugiego modelu."""

    id: str
    question: str
    expected_sources: list[str] = Field(default_factory=list)
    expected_facts: list[str] = Field(default_factory=list)
    expect_insufficient: bool = False


def load_questions(path: Path) -> list[EvalQuestion]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("Plik pytań musi zawierać listę.")
    return [EvalQuestion.model_validate(item) for item in raw]


def source_hit(paths: list[str], expected: list[str]) -> bool:
    """Każdy oczekiwany fragment ścieżki musi wystąpić w którymś pobranym pliku."""

    return all(any(needle in path for path in paths) for needle in expected)


def facts_hit(answer: str, facts: list[str], insufficient: bool) -> bool:
    if not facts:
        return True
    if insufficient:
        return False
    folded = answer.casefold()
    return all(fact.casefold() in folded for fact in facts)


def flag_hit(actual: bool, expected: bool) -> bool:
    return actual is expected
