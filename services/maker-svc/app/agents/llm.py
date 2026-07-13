"""BedrockModel factory. One model client per role, created lazily and shared across threads
(boto3 clients are thread-safe; Strands Agent instances are created per-call in the decomposer)."""

from __future__ import annotations

import functools

from strands.models import BedrockModel

from ..config import settings


@functools.lru_cache(maxsize=8)
def _model(model_id: str, max_tokens: int, temperature: float) -> BedrockModel:
    return BedrockModel(
        model_id=model_id,
        region_name=settings.aws_region,
        max_tokens=max_tokens,
        temperature=temperature,
    )


def major_model() -> BedrockModel:
    return _model(settings.major_model, 4000, 0.4)


def worker_model() -> BedrockModel:
    return _model(settings.worker_model, 4000, 0.5)


def validator_model() -> BedrockModel:
    return _model(settings.validator_model, 2000, 0.2)
