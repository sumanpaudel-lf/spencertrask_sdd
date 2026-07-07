"""Domain model for a stored asset and its DynamoDB item mapping."""

from typing import Any

from pydantic import BaseModel

from .schemas import AssetStatus


class Asset(BaseModel):
    tenant_id: str
    asset_id: str
    purpose: str
    logical_name: str
    mime: str
    size: int
    s3_key: str
    status: AssetStatus
    etag: str | None = None
    created_at: str
    updated_at: str

    def to_item(self) -> dict[str, Any]:
        """DynamoDB item — omit null attributes (DynamoDB has no SQL NULL)."""
        return self.model_dump(exclude_none=True, mode="json")

    @classmethod
    def from_item(cls, item: dict[str, Any]) -> "Asset":
        # DynamoDB returns numbers as Decimal; pydantic coerces to int.
        return cls.model_validate(item)
