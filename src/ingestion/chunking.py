"""Podział tekstu na fragmenty. Nagłówek zostaje przy fragmencie, identyfikator jest stabilny."""

import hashlib
import re
import uuid

from domain.models import Chunk, Document

# Stała przestrzeń UUID. Ten sam klucz zawsze daje ten sam identyfikator.
_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "jr-ai-rag:chunk")
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def make_chunk_id(source_path: str, section: str | None, index: int, text: str) -> str:
    """Identyfikator z ścieżki, sekcji, numeru i skrótu treści.

    Sam numer fragmentu nie wystarczy: po edycji akapity się przesuwają.
    Skrót treści sprawia, że zmieniony akapit dostaje nowy identyfikator.
    """

    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    key = f"{source_path}\n{section or ''}\n{index}\n{digest}"
    return str(uuid.uuid5(_NAMESPACE, key))


def windows(text: str, size: int, overlap: int) -> list[str]:
    """Tnie tekst na okna znakowe. Ostatnie okno domyka resztę tekstu."""

    if overlap >= size:
        raise ValueError("CHUNK_OVERLAP musi być mniejszy niż CHUNK_SIZE.")
    if len(text) <= size:
        return [text]
    step = size - overlap
    parts: list[str] = []
    start = 0
    while start < len(text):
        parts.append(text[start : start + size])
        if start + size >= len(text):
            break
        start += step
    return parts


def split_markdown(text: str) -> list[tuple[str | None, str]]:
    """Dzieli Markdown na sekcje. Ścieżka nagłówków to np. 'Architektura > Ruch'."""

    sections: list[tuple[str | None, str]] = []
    headings: list[tuple[int, str]] = []
    buffer: list[str] = []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        buffer.clear()
        if not body:
            return
        section = " > ".join(title for _, title in headings) or None
        sections.append((section, body))

    for line in text.splitlines():
        match = _HEADING.match(line)
        if match is None:
            buffer.append(line)
            continue
        flush()
        level = len(match.group(1))
        title = match.group(2).strip()
        headings = [(item_level, item) for item_level, item in headings if item_level < level]
        headings.append((level, title))
    flush()
    return sections


def chunk_document(document: Document, *, size: int, overlap: int, markdown: bool) -> list[Chunk]:
    """Zwraca fragmenty. Nagłówek jest dopisany do treści, żeby nie zniknął w kolejnym oknie."""

    pieces = _pieces(document, markdown)
    chunks: list[Chunk] = []
    for section, body, page in pieces:
        for index, part in enumerate(windows(body, size, overlap)):
            text = f"{section}\n{part}" if section else part
            chunks.append(
                Chunk(
                    chunk_id=make_chunk_id(document.source_path, section, index, text),
                    source_path=document.source_path,
                    system=document.system,
                    doc_type=document.doc_type,
                    doc_date=document.doc_date,
                    section=section,
                    page=page,
                    chunk_index=index,
                    text=text,
                )
            )
    return chunks


def _pieces(document: Document, markdown: bool) -> list[tuple[str | None, str, int | None]]:
    if document.pages:
        return [
            (None, page.text.strip(), page.number) for page in document.pages if page.text.strip()
        ]
    if markdown:
        return [(section, body, None) for section, body in split_markdown(document.text)]
    body = document.text.strip()
    if not body:
        return []
    return [(None, body, None)]
