import asyncio
import json
from typing import Any

import boto3
from botocore.exceptions import ClientError

from ..config import settings


def _resource_kwargs() -> dict[str, Any]:
    kw: dict[str, Any] = {"region_name": settings.aws_region}
    if settings.dynamo_endpoint_url:
        kw["endpoint_url"] = settings.dynamo_endpoint_url
    if settings.aws_access_key_id and settings.aws_secret_access_key:
        kw["aws_access_key_id"] = settings.aws_access_key_id
        kw["aws_secret_access_key"] = settings.aws_secret_access_key
        # Temporary (SSO/STS) creds also need the session token, else DynamoDB rejects the
        # request with UnrecognizedClientException even though the key/secret are valid.
        if settings.aws_session_token:
            kw["aws_session_token"] = settings.aws_session_token
    return kw


class DecisionStore:
    """DynamoDB persistence for council decision reports.

    Keyed by (company_id, proposal_id) — the report is stored as a JSON attribute so numeric
    confidences round-trip without Decimal coercion. Idempotency lives on the primary key.
    """

    def __init__(self) -> None:
        self._resource = boto3.resource("dynamodb", **_resource_kwargs())
        self._table = self._resource.Table(settings.dynamo_table)

    def ensure_table(self) -> None:
        client = self._resource.meta.client
        try:
            client.describe_table(TableName=settings.dynamo_table)
            return
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ResourceNotFoundException":
                raise
        client.create_table(
            TableName=settings.dynamo_table,
            KeySchema=[
                {"AttributeName": "company_id", "KeyType": "HASH"},
                {"AttributeName": "proposal_id", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "company_id", "AttributeType": "S"},
                {"AttributeName": "proposal_id", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        client.get_waiter("table_exists").wait(TableName=settings.dynamo_table)

    async def put(self, company_id: str, proposal_id: str, report: dict) -> None:
        item = {"company_id": company_id, "proposal_id": proposal_id, "report": json.dumps(report)}
        await asyncio.to_thread(self._table.put_item, Item=item)

    async def get(self, company_id: str, proposal_id: str) -> dict | None:
        def _get() -> dict | None:
            resp = self._table.get_item(Key={"company_id": company_id, "proposal_id": proposal_id})
            item = resp.get("Item")
            return json.loads(item["report"]) if item else None

        return await asyncio.to_thread(_get)

    async def ping(self) -> bool:
        await asyncio.to_thread(self._resource.meta.client.describe_table, TableName=settings.dynamo_table)
        return True


store = DecisionStore()
