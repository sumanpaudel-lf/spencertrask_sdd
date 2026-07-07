from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .config import get_settings
from .deps import get_service
from .exceptions import DomainError, ValidationError, problem_response
from .observability import RequestContextMiddleware, configure_logging, get_logger
from .router import router


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()
    if not settings.admin_key:
        get_logger("file_upload.startup").warning(
            "FUP_ADMIN_KEY is unset: the X-Admin-Key gate is OPEN. Set it in production."
        )
    if settings.bootstrap_resources:
        # Local convenience only (MinIO + dynamodb-local). No-op on provisioned AWS.
        svc = get_service()
        svc._storage.ensure_bucket()  # noqa: SLF001
        svc._repo.ensure_table()  # noqa: SLF001
        get_logger("file_upload.startup").info("bootstrapped S3 bucket + DynamoDB table")
    yield


app = FastAPI(title="File Upload Service", version="0.1.0", lifespan=lifespan)
app.add_middleware(RequestContextMiddleware)
app.include_router(router)


@app.exception_handler(DomainError)
async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
    return problem_response(request, exc)


@app.exception_handler(RequestValidationError)
async def handle_request_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
    err = ValidationError(detail="; ".join(e["msg"] for e in exc.errors()))
    return problem_response(request, err)


@app.get("/api/v1/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
