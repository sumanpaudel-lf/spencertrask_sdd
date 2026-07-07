import re
from datetime import datetime

from ulid import ULID

from .config import Settings
from .exceptions import NotFoundError, PayloadTooLargeError, ValidationError
from .models import Asset
from .repository import AssetRepository
from .schemas import AssetRead
from .storage import S3Storage, StoredObject

_PURPOSE_RE = re.compile(r"^[a-z0-9\-]{1,64}$")


class FileService:
    """All storage mechanics (S3 keys, DynamoDB, etc.) live here. The API only speaks
    upload / download / metadata — callers never see how bytes are stored."""

    def __init__(self, settings: Settings, repo: AssetRepository, storage: S3Storage) -> None:
        self._settings = settings
        self._repo = repo
        self._storage = storage

    def upload(
        self, tenant_id: str, purpose: str, logical_name: str, mime: str, data: bytes
    ) -> AssetRead:
        """Store an uploaded file: validate, write to blob storage, record metadata."""
        self._validate_purpose(purpose)
        self._validate_name(logical_name)
        self._guard(mime, len(data))

        asset_id = str(ULID())
        key = self._storage.object_key(tenant_id, purpose, asset_id, logical_name)
        head = self._storage.put_object(key, data, mime)
        asset = self._repo.create(
            tenant_id=tenant_id, asset_id=asset_id, purpose=purpose, logical_name=logical_name,
            mime=mime, size=head.size, s3_key=key, etag=head.etag,
        )
        return self._to_read(asset)

    def get(self, tenant_id: str, asset_id: str) -> AssetRead:
        return self._to_read(self._require_asset(tenant_id, asset_id))

    def download(self, tenant_id: str, asset_id: str) -> tuple[Asset, StoredObject]:
        """Return the asset metadata + an open byte stream from storage."""
        asset = self._require_asset(tenant_id, asset_id)
        return asset, self._storage.get_object(asset.s3_key)

    # ------------------------------------------------------------------ internals
    def _guard(self, mime: str, size: int) -> None:
        if mime not in self._settings.allowed_mimes:
            raise ValidationError(f"mime '{mime}' is not in the allow-list")
        if size <= 0:
            raise ValidationError("file is empty")
        if size > self._settings.max_upload_bytes:
            raise PayloadTooLargeError(f"size {size} exceeds max {self._settings.max_upload_bytes}")

    @staticmethod
    def _validate_name(logical_name: str) -> None:
        if not logical_name or len(logical_name) > 255:
            raise ValidationError("logical_name must be 1..255 chars")
        if "/" in logical_name or "\\" in logical_name or ".." in logical_name:
            raise ValidationError("logical_name must not contain path separators")

    @staticmethod
    def _validate_purpose(purpose: str) -> None:
        if not _PURPOSE_RE.match(purpose):
            raise ValidationError("purpose must match ^[a-z0-9-]{1,64}$")

    def _require_asset(self, tenant_id: str, asset_id: str) -> Asset:
        asset = self._repo.get(tenant_id=tenant_id, asset_id=asset_id)
        if asset is None:
            raise NotFoundError(f"asset '{asset_id}' not found")
        return asset

    @staticmethod
    def _to_read(asset: Asset) -> AssetRead:
        return AssetRead(
            asset_id=asset.asset_id, tenant_id=asset.tenant_id, purpose=asset.purpose,
            logical_name=asset.logical_name, mime=asset.mime, status=asset.status,
            size_bytes=asset.size,
            created_at=datetime.fromisoformat(asset.created_at),
            updated_at=datetime.fromisoformat(asset.updated_at),
        )
