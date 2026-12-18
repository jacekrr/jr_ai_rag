"""Odczyt plików, w tym puste, uszkodzone i z metadanymi."""

from datetime import date

import pytest
from pypdf import PdfWriter

from domain.exceptions import DocumentParseError
from ingestion.chunking import chunk_document
from ingestion.loaders import load_document


def test_missing_file(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        load_document(tmp_path / "brak.md", "brak.md")


def test_empty_file_yields_no_chunks(tmp_path) -> None:
    path = tmp_path / "pusty.txt"
    path.write_text("", encoding="utf-8")
    document = load_document(path, "pusty.txt")
    assert document.text == ""
    assert chunk_document(document, size=100, overlap=0, markdown=False) == []


def test_front_matter_sets_metadata_and_ignores_unknown_fields(tmp_path) -> None:
    path = tmp_path / "nota.md"
    path.write_text(
        "\n".join(
            [
                "---",
                "system: Atlas",
                "doc_type: architecture",
                "doc_date: 2024-01-15",
                "extra: pomin",
                "---",
                "# Tytul",
                "",
                "Tresc",
            ]
        ),
        encoding="utf-8",
    )
    document = load_document(path, "nota.md")
    assert document.system == "Atlas"
    assert document.doc_type == "architecture"
    assert document.doc_date == date(2024, 1, 15)
    assert document.text.startswith("# Tytul")


def test_bad_date_is_a_parse_error(tmp_path) -> None:
    path = tmp_path / "zla-data.md"
    path.write_text("---\ndoc_date: nie-data\n---\nTresc\n", encoding="utf-8")
    with pytest.raises(DocumentParseError):
        load_document(path, "zla-data.md")


def test_unsupported_suffix(tmp_path) -> None:
    path = tmp_path / "obraz.png"
    path.write_bytes(b"x")
    with pytest.raises(DocumentParseError):
        load_document(path, "obraz.png")


def test_broken_pdf(tmp_path) -> None:
    path = tmp_path / "zly.pdf"
    path.write_bytes(b"to nie jest pdf")
    with pytest.raises(DocumentParseError):
        load_document(path, "zly.pdf")


def test_blank_pdf_has_a_page(tmp_path) -> None:
    path = tmp_path / "pusty.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    with path.open("wb") as handle:
        writer.write(handle)
    document = load_document(path, "pusty.pdf")
    assert document.pages[0].number == 1
