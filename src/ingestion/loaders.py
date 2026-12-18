"""Odczyt plików .md, .txt i .pdf do jednego modelu dokumentu."""

from datetime import date
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from domain.exceptions import DocumentParseError
from domain.models import Document, PageText

SUPPORTED_SUFFIXES = {".md", ".txt", ".pdf"}


def load_document(path: Path, source_path: str, system: str = "", doc_type: str = "") -> Document:
    """Czyta jeden plik. `source_path` jest ścieżką względem korpusu, nie ścieżką dyskową."""

    if not path.is_file():
        raise FileNotFoundError(f"Nie znaleziono pliku: {source_path}")
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _load_pdf(path, source_path, system, doc_type)
    if suffix in {".md", ".txt"}:
        return _load_text(path, source_path, system, doc_type, markdown=suffix == ".md")
    raise DocumentParseError(f"Nieobsługiwane rozszerzenie: {suffix}")


def _load_text(
    path: Path,
    source_path: str,
    system: str,
    doc_type: str,
    *,
    markdown: bool,
) -> Document:
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise DocumentParseError(f"Plik nie jest UTF-8: {source_path}") from exc
    meta: dict[str, str] = {}
    body = raw
    if markdown:
        meta, body = split_front_matter(raw)
    return Document(
        source_path=source_path,
        text=body,
        system=meta.get("system") or system,
        doc_type=meta.get("doc_type") or doc_type,
        doc_date=_parse_date(meta.get("doc_date")),
    )


def _load_pdf(path: Path, source_path: str, system: str, doc_type: str) -> Document:
    try:
        reader = PdfReader(str(path), strict=True)
        pages = [
            PageText(number=number, text=page.extract_text() or "")
            for number, page in enumerate(reader.pages, start=1)
        ]
    except (PyPdfError, OSError, ValueError) as exc:
        raise DocumentParseError(f"Nie można odczytać PDF: {source_path}") from exc
    text = "\n\n".join(page.text for page in pages if page.text.strip())
    return Document(
        source_path=source_path,
        text=text,
        system=system,
        doc_type=doc_type,
        pages=pages,
    )


def split_front_matter(text: str) -> tuple[dict[str, str], str]:
    """Czyta tylko system, doc_type i doc_date z bloku ---. Reszta pól jest ignorowana."""

    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = next(
        (index for index, line in enumerate(lines[1:], start=1) if line.strip() == "---"), None
    )
    if end is None:
        return {}, text
    meta: dict[str, str] = {}
    for line in lines[1:end]:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip()] = value.strip()
    kept = {key: meta[key] for key in ("system", "doc_type", "doc_date") if key in meta}
    body = "\n".join(lines[end + 1 :]).lstrip("\n")
    return kept, body


def _parse_date(value: str | None) -> date | None:
    if value is None or value.strip() == "":
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise DocumentParseError(f"Niepoprawna data dokumentu: {value}") from exc
