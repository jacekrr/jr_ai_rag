"""Podział tekstu i stabilność identyfikatorów."""

from domain.models import Document
from ingestion.chunking import chunk_document, windows


def test_empty_text_has_no_chunks() -> None:
    document = Document(source_path="a.txt", text="  \n")
    assert chunk_document(document, size=20, overlap=5, markdown=False) == []


def test_short_text_is_one_chunk() -> None:
    document = Document(source_path="a.txt", text="krótko")
    chunks = chunk_document(document, size=100, overlap=10, markdown=False)
    assert len(chunks) == 1
    assert chunks[0].chunk_index == 0
    assert chunks[0].text == "krótko"


def test_windows_overlap() -> None:
    parts = windows("abcdefghijklmnopqrstuvwxyz", size=10, overlap=4)
    assert parts[0] == "abcdefghij"
    assert parts[1].startswith("ghij")


def test_markdown_keeps_heading_path() -> None:
    document = Document(source_path="a.md", text="# Architektura\n\n## Ruch\n\nTylko przez API.")
    chunks = chunk_document(document, size=1000, overlap=0, markdown=True)
    assert len(chunks) == 1
    assert chunks[0].section == "Architektura > Ruch"
    assert chunks[0].text.startswith("Architektura > Ruch\n")


def test_chunk_id_is_stable_until_text_changes() -> None:
    original = Document(source_path="a.txt", text="ta sama tresc")
    first = chunk_document(original, size=100, overlap=0, markdown=False)
    second = chunk_document(original, size=100, overlap=0, markdown=False)
    assert first[0].chunk_id == second[0].chunk_id
    changed = original.model_copy(update={"text": "inna tresc"})
    third = chunk_document(changed, size=100, overlap=0, markdown=False)
    assert third[0].chunk_id != first[0].chunk_id
