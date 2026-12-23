"""The only place that translates business errors into HTTP answers."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.llm.base import LLMNotConfiguredError, LLMRejectedError, LLMUnavailableError
from app.services.agents import AgentNotFoundError, VersionConflictError
from app.services.conversations import (
    AgentArchivedError,
    ConversationBusyError,
    ConversationNotFoundError,
)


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


async def agent_archived(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        {"detail": "The agent is archived. Restore it to talk to it."}, status.HTTP_409_CONFLICT
    )


async def conversation_not_found(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Conversation not found"}, status.HTTP_404_NOT_FOUND)


async def conversation_busy(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        {"detail": "The agent is still answering the previous message."},
        status.HTTP_409_CONFLICT,
    )


# The user cannot fix these, so the answers are generic and the details stay in the log


async def llm_not_configured(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        {"detail": "The AI provider is not configured (ANTHROPIC_API_KEY)."},
        status.HTTP_503_SERVICE_UNAVAILABLE,
    )


async def llm_unavailable(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        {"detail": "The AI provider is busy. Try again in a moment."},
        status.HTTP_503_SERVICE_UNAVAILABLE,
    )


async def llm_rejected(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        {"detail": "The AI provider rejected the request."}, status.HTTP_502_BAD_GATEWAY
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AgentNotFoundError, agent_not_found)
    app.add_exception_handler(VersionConflictError, version_conflict)
    app.add_exception_handler(AgentArchivedError, agent_archived)
    app.add_exception_handler(ConversationNotFoundError, conversation_not_found)
    app.add_exception_handler(ConversationBusyError, conversation_busy)
    app.add_exception_handler(LLMNotConfiguredError, llm_not_configured)
    app.add_exception_handler(LLMUnavailableError, llm_unavailable)
    app.add_exception_handler(LLMRejectedError, llm_rejected)
