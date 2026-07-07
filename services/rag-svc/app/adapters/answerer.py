import asyncio

import boto3

from ..config import settings

_SYSTEM = (
    "You are ST3's retrieval assistant. Answer the user's question using ONLY the provided "
    "context chunks. Be specific and cite figures/values from the context. If the answer is not "
    "in the context, say so plainly. Keep it concise (a few sentences)."
)


class BedrockAnswerer:
    """Synthesizes a grounded answer from retrieved chunks via Claude Haiku 4.5 (Bedrock Converse)."""

    def __init__(self) -> None:
        self._client = boto3.client("bedrock-runtime", region_name=settings.aws_region)

    def _invoke(self, question: str, chunks: list[str]) -> str:
        context = "\n\n".join(f"[chunk {i + 1}]\n{c}" for i, c in enumerate(chunks))
        user = f"Context:\n{context}\n\nQuestion: {question}"
        resp = self._client.converse(
            modelId=settings.answer_model,
            system=[{"text": _SYSTEM}],
            messages=[{"role": "user", "content": [{"text": user}]}],
            inferenceConfig={"maxTokens": settings.answer_max_tokens, "temperature": 0},
        )
        return resp["output"]["message"]["content"][0]["text"].strip()

    async def answer(self, question: str, chunks: list[str]) -> tuple[str, str]:
        if not chunks:
            return "No relevant context was retrieved for this question.", settings.answer_model
        text = await asyncio.to_thread(self._invoke, question, chunks)
        return text, settings.answer_model


def get_answerer() -> BedrockAnswerer:
    return BedrockAnswerer()
