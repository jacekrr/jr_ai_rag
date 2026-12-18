"""Odczyt JSON-a z modelu. Gdy schemat nie pasuje, jedna ponowna próba."""

import logging

from pydantic import ValidationError

from domain.exceptions import ResponseValidationError
from domain.models import LlmPayload
from domain.protocols import ChatModel
from generation.prompts import SYSTEM_PROMPT

logger = logging.getLogger(__name__)


async def complete_json(chat: ChatModel, user: str) -> LlmPayload:
    """Prosi o JSON i powtarza raz, gdy walidacja się nie uda."""

    last_error = "brak"
    prompt = user
    for attempt in range(2):
        raw = await chat.complete(SYSTEM_PROMPT, prompt)
        try:
            return _parse_payload(raw)
        except ValidationError as exc:
            last_error = str(exc)[:500]
            logger.info("Odrzucono JSON modelu, próba %s", attempt + 1)
            prompt = f"{user}\n\nPoprzednia odpowiedź nie pasowała do schematu: {last_error}"
    raise ResponseValidationError("Model nie zwrócił poprawnego JSON-a.")


def _parse_payload(raw: str) -> LlmPayload:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        if text.endswith("```"):
            text = text[: -len("```")]
        text = text.strip()
    return LlmPayload.model_validate_json(text)
