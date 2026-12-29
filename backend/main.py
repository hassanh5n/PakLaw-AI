from __future__ import annotations

from contextlib import asynccontextmanager

if not __package__:  # uvicorn main:app from the backend directory
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from anyio import to_thread
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from core.firm_paths import VaultUnavailable
from fastapi.middleware.cors import CORSMiddleware

from backend.config import EAGER_MODEL_LOAD, FRONTEND_ORIGINS, INDEX_ROOT, USERS_DB_PATH
from backend.routers import auth, ingest, search

from core.access_control import initialize_user_store

@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_user_store(db_path=str(USERS_DB_PATH))
    if EAGER_MODEL_LOAD:
        from core.retriever import get_embedding_backend, get_reranker_backend

        await to_thread.run_sync(get_embedding_backend)
        await to_thread.run_sync(get_reranker_backend)
    yield


app = FastAPI(
    title="PakLaw AI API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # FastAPI's default body includes raw passwords, invitations and queries.
    error = exc.errors()[0]
    return JSONResponse(status_code=422, content={"detail": f"{error['loc'][-1]}: {error['msg']}"})


@app.exception_handler(VaultUnavailable)
async def unavailable(request, exc):
    return JSONResponse(status_code=503, content={"detail": "Firm storage is currently unavailable."})


app.include_router(auth.router)
app.include_router(search.router)
app.include_router(ingest.router)


@app.get("/health")
async def health() -> dict[str, str | bool]:
    return {
        "ok": True,
        "index_root": str(INDEX_ROOT),
    }
