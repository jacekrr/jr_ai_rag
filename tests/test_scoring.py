"""Metryki ewaluacji i kompletność zestawu pytań."""

from pathlib import Path

from evals.scoring import facts_hit, flag_hit, load_questions, source_hit

QUESTIONS = Path(__file__).parents[1] / "evals" / "questions.yaml"


def test_source_hit_requires_every_expected_path() -> None:
    assert source_hit(["docs/architektura.md"], ["architektura.md"])
    assert not source_hit(["docs/inne.md"], ["architektura.md"])
    assert not source_hit(["docs/architektura.md"], ["architektura.md", "wdrozenie.md"])
    assert source_hit([], [])


def test_facts_are_case_insensitive_substrings() -> None:
    assert facts_hit("Atlas używa Postgres.", ["postgres"], insufficient=False)
    assert not facts_hit("nie wiem", ["postgres"], insufficient=False)
    assert not facts_hit("Postgres", ["postgres"], insufficient=True)
    assert facts_hit("cokolwiek", [], insufficient=True)


def test_flag() -> None:
    assert flag_hit(True, True)
    assert not flag_hit(False, True)


def test_question_set_covers_known_and_unknown() -> None:
    questions = load_questions(QUESTIONS)
    assert len(questions) == 20
    assert any(item.expect_insufficient for item in questions)
    assert any(item.expected_facts for item in questions)
