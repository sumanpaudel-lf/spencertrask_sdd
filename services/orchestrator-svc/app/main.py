from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import health, pipeline
from .clients.http import close_client, init_client
from .core.errors import OrchestratorError
from .core.logging import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    init_client()
    try:
        yield
    finally:
        await close_client()


app = FastAPI(
    title="ST3 Orchestrator Service",
    version="0.1.0",
    description="Wires file-svc, rag-svc, maker-svc and council-svc into one venture-planning pipeline.",
    lifespan=lifespan,
)


@app.exception_handler(OrchestratorError)
async def orchestrator_error_handler(
    _: Request, exc: OrchestratorError
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code, content={"code": exc.code, "detail": exc.detail}
    )


app.include_router(health.router)
app.include_router(pipeline.router)
