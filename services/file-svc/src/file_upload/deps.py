import secrets
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Header

from .config import Settings, get_settings
from .exceptions import UnauthorizedError, ValidationError
from .repository import AssetRepository
from .service import FileService
from .storage import S3Storage


@lru_cache
def _service_singleton() -> FileService:
    settings = get_settings()
    return FileService(settings, AssetRepository(settings), S3Storage(settings))


def get_service() -> FileService:
    return _service_singleton()


def get_tenant_id(
    x_tenant_id: Annotated[str | None, Header()] = None,
    x_company_id: Annotated[str | None, Header()] = None,
) -> str:
    """Resolve tenant context from the X-Tenant-Id (or X-Company-Id) header.

    Stand-in for the JWT `tid` claim; real auth is future work. The header value carries
    `company_id` (RECONCILE-01) — both header names are accepted for cross-service uniformity.
    """
    tenant = (x_tenant_id or x_company_id or "").strip()
    if not tenant:
        raise ValidationError("X-Tenant-Id (or X-Company-Id) header is required")
    return tenant


SettingsDep = Annotated[Settings, Depends(get_settings)]


def verify_admin_key(
    settings: SettingsDep,
    x_admin_key: Annotated[str | None, Header()] = None,
) -> None:
    """Static admin temp key gate (MVP auth) for every /files endpoint.

    When `FUP_ADMIN_KEY` is unset the gate is open (dev/local); production sets it. A
    constant-time compare avoids leaking the key length via timing.
    """
    expected = settings.admin_key
    if not expected:
        return  # unconfigured -> open gate (dev). Startup warning emitted in main.
    if not x_admin_key or not secrets.compare_digest(x_admin_key, expected):
        raise UnauthorizedError("missing or invalid X-Admin-Key")


ServiceDep = Annotated[FileService, Depends(get_service)]
TenantDep = Annotated[str, Depends(get_tenant_id)]
AdminDep = Annotated[None, Depends(verify_admin_key)]
