"""The only place that translates business errors into HTTP answers."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.llm.base import LLMError, LLMNotConfiguredError, LLMUnavailableError, LLMUnreachableError
from app.schemas.conversation import ErrorEvent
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
        # code: the screen must tell the conflicts apart without reading the sentence
        {"code": "agent_archived", "detail": "The agent is archived. Restore it to talk to it."},
        status.HTTP_409_CONFLICT,
    )


async def conversation_not_found(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Conversation not found"}, status.HTTP_404_NOT_FOUND)


async def conversation_busy(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        {
            "code": "conversation_busy",
            "detail": "The agent is still answering the previous message.",
        },
        status.HTTP_409_CONFLICT,
    )


def to_error_event(error: LLMError) -> ErrorEvent:
    """Explain a failure to the user, who cannot fix these: the details stay in the log.

    They happen after the answer started with status 200, so they travel as an event.
    """
    match error:
        case LLMNotConfiguredError():
            return ErrorEvent(
                code="not_configured",
                detail="The AI provider is not configured (ANTHROPIC_API_KEY).",
            )
        # before LLMUnavailableError, which is its base class
        case LLMUnreachableError():
            return ErrorEvent(
                code="unreachable",
                detail="Could not reach the AI provider. Check the server's internet connection.",
            )
        case LLMUnavailableError():
            return ErrorEvent(
                code="unavailable", detail="The AI provider is busy. Try again in a moment."
            )
        case _:
            return ErrorEvent(code="rejected", detail="The AI provider rejected the request.")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AgentNotFoundError, agent_not_found)
    app.add_exception_handler(VersionConflictError, version_conflict)
    app.add_exception_handler(AgentArchivedError, agent_archived)
    app.add_exception_handler(ConversationNotFoundError, conversation_not_found)
    app.add_exception_handler(ConversationBusyError, conversation_busy)
