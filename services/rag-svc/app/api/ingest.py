from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile

from ..core.trusted_context import trusted_context
from ..models.schemas import IngestRequest, IngestResult, TenantContext
from ..services import rag_service

router = APIRouter(prefix="/v1/contents", tags=["ingest"])


@router.post("/ingest", response_model=IngestResult)
async def ingest_text(req: IngestRequest, ctx: TenantContext = Depends(trusted_context)) -> IngestResult:
    """Ingest a raw text block."""
    return await rag_service.ingest_text(ctx, req)


@router.post("/ingest-file", response_model=IngestResult)
async def ingest_file(
    ctx: Annotated[TenantContext, Depends(trusted_context)],
    file: Annotated[UploadFile, File(description="PDF/DOCX to parse with LiteParse")],
    title: Annotated[str | None, Form()] = None,
    document_category: Annotated[str, Form()] = "Category_IV_Develop_Your_Business_Plan",
) -> IngestResult:
    """Parse a file with LiteParse (local), chunk (naive + semantic), embed (Titan), index."""
    data = await file.read()
    name = file.filename or "upload.pdf"
    return await rag_service.ingest_file(ctx, name, data, title or name, document_category)
