"""Treść promptu. Ten moduł nie wywołuje sieci."""

from collections.abc import Sequence

from domain.models import RetrievedChunk

SYSTEM_PROMPT = """\
Odpowiadasz wyłącznie na podstawie źródeł z wiadomości użytkownika.
Nie dopowiadaj faktów spoza nich. Nazwy własne i liczby zostaw tak, jak w źródle.
Zwróć wyłącznie JSON o polach answer, used_source_numbers, insufficient_context.
used_source_numbers to numery źródeł, z których naprawdę skorzystałeś.
Gdy źródeł brak albo nie ma w nich odpowiedzi, ustaw insufficient_context na true
i used_source_numbers na pustą listę.\
"""


def build_user_prompt(question: str, hits: Sequence[RetrievedChunk]) -> str:
    """Składa pytanie i ponumerowane wycinki. Numer [1] odpowiada pierwszemu fragmentowi."""

    blocks: list[str] = []
    for number, hit in enumerate(hits, start=1):
        place = hit.section or "brak sekcji"
        page = f", strona {hit.page}" if hit.page else ""
        blocks.append(f"[{number}] plik: {hit.source_path}, sekcja: {place}{page}\n{hit.text}")
    sources = "\n\n".join(blocks)
    return f"Pytanie: {question}\n\nŹródła:\n{sources}"
