from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .adapters.decision_store import store
from .api import decisions, health, vote
from .config import settings
from .core.errors import CouncilError
from .core.logging import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    if settings.bootstrap_resources:
        store.ensure_table()
    yield


app = FastAPI(title="ST3 LLM Council Service", version="0.2.0", lifespan=lifespan)


@app.exception_handler(CouncilError)
async def council_error_handler(_: Request, exc: CouncilError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"code": exc.code, "detail": str(exc)})


app.include_router(health.router)
app.include_router(vote.router)
app.include_router(decisions.router)
