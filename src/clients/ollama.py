"""Wywołania HTTP do Ollama: embeddingi i czat, z timeoutem z konfiguracji."""

import logging
from collections.abc import Sequence

import httpx

from domain.exceptions import EmbeddingError, LlmError, LlmTimeoutError

logger = logging.getLogger(__name__)


class OllamaClient:
    """Jeden klient HTTP dla embeddingów i czatu. Zamykany przy wyłączeniu aplikacji."""

    def __init__(
        self, base_url: str, llm_model: str, embed_model: str, timeout_s: float, temperature: float
    ) -> None:
        self._llm_model = llm_model
        self._embed_model = embed_model
        self._temperature = temperature
        self._http = httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=timeout_s)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def healthy(self) -> bool:
        """Serwer żyje, gdy GET / zwraca kod 200."""

        try:
            response = await self._http.get("/")
        except httpx.HTTPError:
            logger.warning("Ollama nie odpowiada na %s", self._http.base_url)
            return False
        return response.status_code == 200

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        data = await self._post(
            "/api/embed",
            {"model": self._embed_model, "input": list(texts)},
            EmbeddingError,
        )
        vectors = data.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise EmbeddingError("Ollama zwróciła nieoczekiwany kształt embeddingów.")
        return vectors

    async def complete(self, system: str, user: str) -> str:
        data = await self._post(
            "/api/chat",
            {
                "model": self._llm_model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "stream": False,
                "format": "json",
                "options": {"temperature": self._temperature},
            },
            LlmError,
        )
        message = data.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise LlmError("Ollama nie zwróciła treści odpowiedzi.")
        return message["content"]

    async def _post(
        self, path: str, payload: dict, error_type: type[EmbeddingError] | type[LlmError]
    ) -> dict:
        try:
            response = await self._http.post(path, json=payload)
        except httpx.TimeoutException as exc:
            raise LlmTimeoutError("Ollama nie odpowiedziała w czasie.") from exc
        except httpx.HTTPError as exc:
            raise error_type(f"Ollama niedostępna: {exc}") from exc
        if response.status_code >= 400:
            raise error_type(response.text[:500])
        try:
            data = response.json()
        except ValueError as exc:
            raise error_type("Ollama zwróciła odpowiedź, która nie jest JSON-em.") from exc
        if not isinstance(data, dict):
            raise error_type("Ollama zwróciła nieoczekiwany JSON.")
        return data
