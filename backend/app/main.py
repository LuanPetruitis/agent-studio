from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    agents,
    auth,
    conversations,
    documents,
    health,
    integrations,
    provider_keys,
    tools,
)
from app.api.errors import register_error_handlers
from app.core.body_limit import BodyLimitMiddleware
from app.core.config import get_settings
from app.core.database import create_engine, create_session_factory
from app.core.origin import OriginCheckMiddleware
from app.core.outbound import create_outbound
from app.services.embeddings import LocalEmbedder


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create shared resources at startup and release them at shutdown."""
    settings = get_settings()
    engine = create_engine(settings)
    app.state.session_factory = create_session_factory(engine)
    app.state.http = httpx2.AsyncClient()
    app.state.outbound = create_outbound(settings)
    app.state.embedder = LocalEmbedder(settings.embedding_model_dir)
    try:
        yield
    finally:
        await app.state.outbound.aclose()
        await app.state.http.aclose()
        await engine.dispose()


def create_app() -> FastAPI:
    """Build the application. Uvicorn calls this factory, so importing it has no side effects."""
    app = FastAPI(title="Agent Studio API", version="0.1.0", lifespan=lifespan)
    origins = get_settings().cors_origins
    app.add_middleware(BodyLimitMiddleware)
    app.add_middleware(OriginCheckMiddleware, allowed=origins)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        # lets the page send the session cookie
        allow_credentials=True,
        # only what the frontend uses today; extend it together with new routes
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        # browsers ask permission before sending JSON
        allow_headers=["Content-Type"],
    )
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(agents.router)
    app.include_router(conversations.router)
    app.include_router(documents.router)
    app.include_router(integrations.router)
    app.include_router(tools.router)
    app.include_router(provider_keys.router)
    return app
