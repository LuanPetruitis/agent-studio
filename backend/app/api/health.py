import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.core.database import SessionDep

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok", "unavailable"]
    environment: str
    database: Literal["ok", "unavailable"]
    # None when the extension is not installed or the database is unreachable
    pgvector_version: str | None


@router.get(
    "/health",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": HealthResponse}},
)
async def health(
    response: Response,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Report whether the API can serve requests: database reachable and pgvector enabled."""
    database: Literal["ok", "unavailable"] = "ok"
    pgvector_version: str | None = None

    try:
        pgvector_version = await session.scalar(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        )
    except (SQLAlchemyError, OSError) as exc:
        # The driver raises OSError when the connection is refused or times out.
        # Details go to the log only: this endpoint is public.
        logger.warning("Database health check failed: %s", type(exc).__name__)
        database = "unavailable"

    healthy = database == "ok" and pgvector_version is not None
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if healthy else "unavailable",
        environment=settings.environment,
        database=database,
        pgvector_version=pgvector_version,
    )
