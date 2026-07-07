from fastapi import Request
from fastapi.responses import JSONResponse

ERROR_BASE = "https://files.st3.app/errors"


class DomainError(Exception):
    """Base for errors that map to an RFC 9457 problem+json response."""

    status: int = 500
    slug: str = "internal-error"
    title: str = "Internal Error"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail
        super().__init__(detail or self.title)


class UnauthorizedError(DomainError):
    status = 401
    slug = "unauthorized"
    title = "Unauthorized"


class NotFoundError(DomainError):
    status = 404
    slug = "not-found"
    title = "Resource Not Found"


class ValidationError(DomainError):
    status = 422
    slug = "validation-error"
    title = "Validation Error"


class ConflictError(DomainError):
    status = 409
    slug = "conflict"
    title = "Conflict"


class PayloadTooLargeError(DomainError):
    status = 413
    slug = "payload-too-large"
    title = "Payload Too Large"


def problem_response(request: Request, err: DomainError) -> JSONResponse:
    body: dict[str, object] = {
        "type": f"{ERROR_BASE}/{err.slug}",
        "title": err.title,
        "status": err.status,
        "instance": str(request.url.path),
    }
    if err.detail:
        body["detail"] = err.detail
    return JSONResponse(status_code=err.status, content=body, media_type="application/problem+json")
