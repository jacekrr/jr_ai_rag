"""Błędy domenowe. Warstwa HTTP zamienia je na kody odpowiedzi."""


class AppError(Exception):
    """Bazowy błąd aplikacji. Ma czytelny komunikat dla użytkownika."""


class ConfigurationError(AppError):
    """Konfiguracja jest sprzeczna, na przykład zły rozmiar wektora w kolekcji."""


class CorpusAccessError(AppError):
    """Ścieżka wychodzi poza katalog korpusu."""


class DocumentParseError(AppError):
    """Pliku nie da się odczytać jako dokumentu."""


class EmbeddingError(AppError):
    """Ollama nie policzyła embeddingów."""


class VectorStoreError(AppError):
    """Qdrant odrzucił zapis albo wyszukiwanie."""


class LlmError(AppError):
    """Model czatu nie zwrócił odpowiedzi."""


class LlmTimeoutError(AppError):
    """Upłynął limit czasu Ollama albo Qdrant."""


class ResponseValidationError(AppError):
    """Model nie zwrócił JSON-a zgodnego ze schematem."""
