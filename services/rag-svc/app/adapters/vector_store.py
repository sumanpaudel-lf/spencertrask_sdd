from qdrant_client import AsyncQdrantClient, models

from ..config import settings
from ..models.schemas import TenantContext


class VectorStore:
    """Qdrant adapter. Single shared collection; tenant + role isolation enforced server-side
    on every query via a mandatory payload filter (REQ-RAG-002)."""

    def __init__(self) -> None:
        self._client = AsyncQdrantClient(url=settings.qdrant_url)
        self._collection = settings.qdrant_collection

    async def ensure_collection(self) -> None:
        existing = {c.name for c in (await self._client.get_collections()).collections}
        if self._collection not in existing:
            try:
                await self._client.create_collection(
                    collection_name=self._collection,
                    vectors_config=models.VectorParams(size=settings.vector_dim, distance=models.Distance.COSINE),
                )
            except Exception:  # noqa: BLE001 — concurrent creator won the race; collection now exists
                pass
        # payload indexes are idempotent (create-if-absent) in Qdrant
        for field in ("company_id", "workspace_id", "document_category", "acl_roles"):
            await self._client.create_payload_index(
                self._collection, field_name=field, field_schema=models.PayloadSchemaType.KEYWORD
            )
        await self._client.create_payload_index(
            self._collection, field_name="timestamp", field_schema=models.PayloadSchemaType.INTEGER
        )

    async def upsert(self, point_id: str, vector: list[float], payload: dict) -> None:
        await self._client.upsert(
            collection_name=self._collection,
            points=[models.PointStruct(id=point_id, vector=vector, payload=payload)],
        )

    async def search(
        self,
        ctx: TenantContext,
        vector: list[float],
        limit: int,
        score_threshold: float,
        effective_roles: list[str],
    ) -> list:
        # Mandatory, deny-by-default scope: company match AND role any-match. Resolved from
        # trusted headers only — never the request body.
        flt = models.Filter(
            must=[
                models.FieldCondition(key="company_id", match=models.MatchValue(value=ctx.company_id)),
                models.FieldCondition(key="acl_roles", match=models.MatchAny(any=effective_roles)),
            ]
        )
        resp = await self._client.query_points(
            collection_name=self._collection,
            query=vector,
            limit=limit,
            score_threshold=score_threshold,
            query_filter=flt,
            with_payload=True,
        )
        return resp.points

    async def ping(self) -> bool:
        await self._client.get_collections()
        return True
