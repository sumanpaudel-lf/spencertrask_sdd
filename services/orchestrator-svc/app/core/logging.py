import logging
import sys

from ..config import settings


def configure_logging() -> None:
    """Plain structured-ish logging to stdout. We never log request payloads (decks, proposals,
    grounding text) — only ids, stage names, counts and timings. Mirrors the sibling services."""
    root = logging.getLogger()
    root.setLevel(settings.log_level)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    root.handlers[:] = [handler]
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
