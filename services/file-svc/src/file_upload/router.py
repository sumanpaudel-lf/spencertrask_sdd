from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import StreamingResponse

from .deps import ServiceDep, TenantDep, verify_admin_key
from .schemas import AssetRead

# Every /files endpoint is gated by the admin temp key (X-Admin-Key). /health, defined in
# main.py, stays open for load-balancer liveness checks.
router = APIRouter(prefix="/api/v1/files", tags=["files"], dependencies=[Depends(verify_admin_key)])


@router.post("/upload", response_model=AssetRead, status_code=201)
async def upload_file(
    tenant_id: TenantDep,
    service: ServiceDep,
    file: Annotated[UploadFile, File(description="The file to upload")],
    purpose: Annotated[str, Form(description="Logical bucket, e.g. 'reports'")] = "general",
    logical_name: Annotated[
        str | None, Form(description="Display name shown/renamable in the UI; defaults to the filename")
    ] = None,
) -> AssetRead:
    """Upload a file. The service stores the bytes and records metadata; how/where is internal."""
    data = await file.read()
    name = logical_name or file.filename or "upload.bin"
    mime = file.content_type or "application/octet-stream"
    return service.upload(tenant_id, purpose, name, mime, data)


@router.get("/{asset_id}", response_model=AssetRead)
def get_asset(asset_id: str, tenant_id: TenantDep, service: ServiceDep) -> AssetRead:
    return service.get(tenant_id, asset_id)


@router.get("/{asset_id}/download")
def download_asset(asset_id: str, tenant_id: TenantDep, service: ServiceDep) -> StreamingResponse:
    """Download the file's bytes. (Storage retrieval is internal to the service.)"""
    asset, obj = service.download(tenant_id, asset_id)
    return StreamingResponse(
        obj.stream.iter_chunks(),
        media_type=asset.mime or obj.content_type,
        headers={"Content-Disposition": f'attachment; filename="{asset.logical_name}"'},
    )
