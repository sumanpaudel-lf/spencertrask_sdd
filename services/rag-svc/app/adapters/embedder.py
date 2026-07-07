import asyncio
import json

import boto3

from ..config import settings


class BedrockTitanEmbedder:
    """Real embeddings via Amazon Bedrock Titan Text v2 (1024-dim)."""

    name = "bedrock-titan-v2"

    def __init__(self) -> None:
        self._client = boto3.client("bedrock-runtime", region_name=settings.aws_region)
        self._sem = asyncio.Semaphore(settings.embed_concurrency)

    def _invoke(self, text: str) -> list[float]:
        resp = self._client.invoke_model(
            modelId=settings.titan_model,
            body=json.dumps({"inputText": text[:8000]}),
        )
        return json.loads(resp["body"].read())["embedding"]

    async def embed(self, text: str) -> list[float]:
        async with self._sem:
            return await asyncio.to_thread(self._invoke, text)

    async def embed_many(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.gather(*(self.embed(t) for t in texts))


def get_embedder() -> BedrockTitanEmbedder:
    return BedrockTitanEmbedder()
