from typing import TYPE_CHECKING, Any

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError
from pydantic import BaseModel

from .config import Settings

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client


def _client_kwargs(settings: Settings) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "region_name": settings.aws_region,
        "config": Config(signature_version="s3v4"),
    }
    if settings.s3_endpoint_url:
        kwargs["endpoint_url"] = settings.s3_endpoint_url
    if settings.aws_access_key_id and settings.aws_secret_access_key:
        kwargs["aws_access_key_id"] = settings.aws_access_key_id
        kwargs["aws_secret_access_key"] = settings.aws_secret_access_key
    return kwargs


class ObjectHead(BaseModel):
    size: int
    etag: str


class StoredObject(BaseModel, arbitrary_types_allowed=True):
    stream: Any  # botocore StreamingBody — iterate with .iter_chunks()
    content_type: str
    size: int


class S3Storage:
    """S3 blob storage. Fully internal to the service — callers never see S3 or URLs."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: S3Client = boto3.client("s3", **_client_kwargs(settings))

    @staticmethod
    def object_key(tenant_id: str, purpose: str, asset_id: str, logical_name: str) -> str:
        return f"{tenant_id}/{purpose}/{asset_id}/{logical_name}"

    def ensure_bucket(self) -> None:
        """Create the bucket if missing (local/bootstrap convenience)."""
        try:
            self._client.head_bucket(Bucket=self._settings.s3_bucket)
        except ClientError:
            self._client.create_bucket(Bucket=self._settings.s3_bucket)

    def put_object(self, key: str, data: bytes, mime: str) -> ObjectHead:
        resp = self._client.put_object(
            Bucket=self._settings.s3_bucket, Key=key, Body=data, ContentType=mime
        )
        return ObjectHead(size=len(data), etag=resp["ETag"].strip('"'))

    def get_object(self, key: str) -> StoredObject:
        resp = self._client.get_object(Bucket=self._settings.s3_bucket, Key=key)
        return StoredObject(
            stream=resp["Body"],
            content_type=resp.get("ContentType", "application/octet-stream"),
            size=resp.get("ContentLength", 0),
        )
