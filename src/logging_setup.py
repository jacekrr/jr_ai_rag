"""Jedna konfiguracja logowania dla API i konsoli."""

import logging


def setup_logging(level: str) -> None:
    """Ustawia format logów. Wołane raz na starcie procesu."""

    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
