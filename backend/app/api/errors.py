"""The only place that translates business errors into HTTP answers."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.services.agents import AgentNotFoundError, VersionConflictError


async def agent_not_found(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Agent not found"}, status.HTTP_404_NOT_FOUND)


async def version_conflict(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, VersionConflictError)
    return JSONResponse(
        {
            "detail": "The agent was changed by someone else. Reload it before saving.",
            "current_version": exc.current,
        },
        status.HTTP_409_CONFLICT,
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AgentNotFoundError, agent_not_found)
    app.add_exception_handler(VersionConflictError, version_conflict)
