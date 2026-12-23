from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import agents, health
from app.api.errors import register_error_handlers
from app.core.config import get_settings
from app.core.database import create_engine, create_session_factory


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create shared resources at startup and release them at shutdown."""
    engine = create_engine(get_settings())
    app.state.session_factory = create_session_factory(engine)
    try:
        yield
    finally:
        await engine.dispose()


def create_app() -> FastAPI:
    """Build the application. Uvicorn calls this factory, so importing it has no side effects."""
    app = FastAPI(title="Agent Studio API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        # only what the frontend uses today; extend it together with new routes
        allow_methods=["GET", "POST", "PUT"],
        # browsers ask permission before sending JSON
        allow_headers=["Content-Type"],
    )
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(agents.router)
    return app
