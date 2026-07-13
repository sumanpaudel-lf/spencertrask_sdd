import logging
from contextlib import asynccontextmanager

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import decompose, health
from .core.errors import MakerError
from .core.logging import configure_logging

log = logging.getLogger("maker.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    yield


app = FastAPI(title="ST3 MAKER Execution Engine", version="0.1.0", lifespan=lifespan)

# Map AWS error codes -> (http status, stable error code). Anything unlisted falls through to 502.
_AWS_ERROR_MAP: dict[str, tuple[int, str]] = {
    "ExpiredTokenException": (401, "aws_credentials_expired"),
    "ExpiredToken": (401, "aws_credentials_expired"),
    "UnrecognizedClientException": (401, "aws_credentials_invalid"),
    "InvalidSignatureException": (401, "aws_credentials_invalid"),
    "AccessDeniedException": (403, "aws_access_denied"),
    "ThrottlingException": (429, "bedrock_throttled"),
    "TooManyRequestsException": (429, "bedrock_throttled"),
    "ValidationException": (400, "bedrock_validation_error"),
    "ModelStreamErrorException": (502, "bedrock_stream_error"),
    "ServiceUnavailableException": (503, "bedrock_unavailable"),
}


@app.exception_handler(MakerError)
async def maker_error_handler(_: Request, exc: MakerError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"code": exc.code, "detail": str(exc)})


@app.exception_handler(ClientError)
async def aws_client_error_handler(_: Request, exc: ClientError) -> JSONResponse:
    aws_code = exc.response.get("Error", {}).get("Code", "Unknown")
    status, code = _AWS_ERROR_MAP.get(aws_code, (502, "bedrock_error"))
    detail = exc.response.get("Error", {}).get("Message", str(exc))
    if code == "aws_credentials_expired":
        detail = "AWS credentials expired — re-source fresh SSO creds and restart the service."
    log.error("aws error", extra={"operation": "decompose", "detail": f"{aws_code}: {detail}"})
    return JSONResponse(status_code=status, content={"code": code, "detail": detail, "aws_code": aws_code})


@app.exception_handler(BotoCoreError)
async def botocore_error_handler(_: Request, exc: BotoCoreError) -> JSONResponse:
    log.error("botocore error", extra={"operation": "decompose", "detail": str(exc)})
    return JSONResponse(status_code=502, content={"code": "aws_transport_error", "detail": str(exc)})


app.include_router(health.router)
app.include_router(decompose.router)
