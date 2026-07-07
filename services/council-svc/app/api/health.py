from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ..adapters.decision_store import store

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> JSONResponse:
    details: dict[str, str] = {}
    ok = True
    try:
        await store.ping()
        details["dynamodb"] = "ok"
    except Exception as exc:  # noqa: BLE001
        ok = False
        details["dynamodb"] = f"error: {exc}"
    return JSONResponse(status_code=200 if ok else 503,
                        content={"status": "healthy" if ok else "unhealthy", "details": details})
