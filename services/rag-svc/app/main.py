from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import health, ingest, query
from .core.errors import RagError
from .core.logging import configure_logging
from .deps import vector_store


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    await vector_store.ensure_collection()
    yield


app = FastAPI(title="ST3 RAG Service", version="0.2.0", lifespan=lifespan)


@app.exception_handler(RagError)
async def rag_error_handler(_: Request, exc: RagError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"code": exc.code, "detail": str(exc)})


app.include_router(health.router)
app.include_router(ingest.router)
app.include_router(query.router)
