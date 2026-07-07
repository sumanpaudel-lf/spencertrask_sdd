from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field

# Logical bucket for the file, e.g. "reports", "decks". Lowercase, hyphen-safe.
Purpose = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[a-z0-9\-]+$")]
# Display name shown to the user (and renamable in the UI); the internal id is asset_id.
LogicalName = Annotated[str, Field(min_length=1, max_length=255)]


class AssetStatus(StrEnum):
    uploaded = "uploaded"


class AssetRead(BaseModel):
    asset_id: str
    tenant_id: str
    purpose: str
    logical_name: str
    mime: str
    status: AssetStatus
    size_bytes: int | None = None
    created_at: datetime
    updated_at: datetime
