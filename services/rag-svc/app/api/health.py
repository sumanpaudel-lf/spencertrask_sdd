from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ..deps import vector_store

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> JSONResponse:
    details: dict[str, str] = {}
    ok = True
    try:
        await vector_store.ping()
        details["qdrant"] = "ok"
    except Exception as exc:  # noqa: BLE001
        ok = False
        details["qdrant"] = f"error: {exc}"
    return JSONResponse(status_code=200 if ok else 503,
                        content={"status": "healthy" if ok else "unhealthy", "details": details})
