from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import agents, auth, conversations, health, provider_keys
from app.api.errors import register_error_handlers
from app.core.config import get_settings
from app.core.database import create_engine, create_session_factory
from app.core.origin import OriginCheckMiddleware
from app.llm.anthropic_client import AnthropicLLM, create_anthropic_client
from app.llm.base import UnconfiguredLLM


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create shared resources at startup and release them at shutdown."""
    settings = get_settings()
    engine = create_engine(settings)
    app.state.session_factory = create_session_factory(engine)
    # one client per process: it keeps connections open and reuses them
    anthropic = None
    if settings.anthropic_api_key:
        anthropic = create_anthropic_client(settings.anthropic_api_key.get_secret_value())
    app.state.llm = AnthropicLLM(anthropic) if anthropic else UnconfiguredLLM()
    app.state.http = httpx2.AsyncClient()
    try:
        yield
    finally:
        await app.state.http.aclose()
        if anthropic:
            await anthropic.close()
        await engine.dispose()


def create_app() -> FastAPI:
    """Build the application. Uvicorn calls this factory, so importing it has no side effects."""
    app = FastAPI(title="Agent Studio API", version="0.1.0", lifespan=lifespan)
    origins = get_settings().cors_origins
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
    app.include_router(provider_keys.router)
    return app
