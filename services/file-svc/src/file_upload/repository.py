from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast

import boto3
from botocore.exceptions import ClientError

from .config import Settings
from .models import Asset
from .schemas import AssetStatus

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _resource_kwargs(settings: Settings) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"region_name": settings.aws_region}
    if settings.dynamo_endpoint_url:
        kwargs["endpoint_url"] = settings.dynamo_endpoint_url
    if settings.aws_access_key_id and settings.aws_secret_access_key:
        kwargs["aws_access_key_id"] = settings.aws_access_key_id
        kwargs["aws_secret_access_key"] = settings.aws_secret_access_key
    return kwargs


class AssetRepository:
    """DynamoDB persistence for asset metadata.

    Every operation is scoped by tenant_id (the partition key): a tenant can never read
    or mutate another tenant's asset — a wrong-tenant key simply misses. Isolation invariant.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._resource = boto3.resource("dynamodb", **_resource_kwargs(settings))
        self._table: Table = self._resource.Table(settings.dynamo_table)

    def ensure_table(self) -> None:
        """Create the table if missing (local/bootstrap convenience). PK=tenant_id, SK=asset_id."""
        client = self._resource.meta.client
        try:
            client.describe_table(TableName=self._settings.dynamo_table)
            return
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ResourceNotFoundException":
                raise
        client.create_table(
            TableName=self._settings.dynamo_table,
            KeySchema=[
                {"AttributeName": "tenant_id", "KeyType": "HASH"},
                {"AttributeName": "asset_id", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "tenant_id", "AttributeType": "S"},
                {"AttributeName": "asset_id", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        client.get_waiter("table_exists").wait(TableName=self._settings.dynamo_table)

    def create(
        self, *, tenant_id: str, asset_id: str, purpose: str, logical_name: str,
        mime: str, size: int, s3_key: str, etag: str,
    ) -> Asset:
        now = _now()
        asset = Asset(
            tenant_id=tenant_id, asset_id=asset_id, purpose=purpose, logical_name=logical_name,
            mime=mime, size=size, s3_key=s3_key, status=AssetStatus.uploaded, etag=etag,
            created_at=now, updated_at=now,
        )
        self._table.put_item(Item=asset.to_item())
        return asset

    def get(self, *, tenant_id: str, asset_id: str) -> Asset | None:
        resp = self._table.get_item(Key={"tenant_id": tenant_id, "asset_id": asset_id})
        item = resp.get("Item")
        if item is None:
            return None
        return Asset.from_item(cast("dict[str, object]", item))
