import asyncio

import boto3
from botocore.exceptions import ClientError

from ..config import settings

_client = boto3.client("bedrock-runtime", region_name=settings.aws_region)


def _converse(model: str, system: str, user: str, max_tokens: int, effort: str | None) -> str:
    kwargs = {
        "modelId": model,
        "system": [{"text": system}],
        "messages": [{"role": "user", "content": [{"text": user}]}],
        "inferenceConfig": {"maxTokens": max_tokens, "temperature": 0},
    }
    if effort:
        # Best-effort passthrough of reasoning effort; not all Bedrock models accept it.
        try:
            return _extract(_client.converse(**kwargs, additionalModelRequestFields={"reasoning_effort": effort}))
        except ClientError:
            pass
    return _extract(_client.converse(**kwargs))


def _extract(resp: dict) -> str:
    for block in resp["output"]["message"]["content"]:
        if "text" in block:
            return block["text"].strip()
    return ""


async def converse(model: str, system: str, user: str, max_tokens: int, effort: str | None = None) -> str:
    return await asyncio.to_thread(_converse, model, system, user, max_tokens, effort)
