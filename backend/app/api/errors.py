"""The only place that translates business errors into HTTP answers."""

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.auth import NotSignedInError
from app.llm.base import LLMError, LLMNotConfiguredError, LLMUnavailableError, LLMUnreachableError
from app.schemas.conversation import ErrorEvent
from app.services.agents import AgentNotFoundError, VersionConflictError
from app.services.auth import EmailTakenError, InvalidCredentialsError
from app.services.conversations import (
    AgentArchivedError,
    ConversationBusyError,
    ConversationNotFoundError,
)


async def invalid_request(_: Request, exc: Exception) -> JSONResponse:
    """The default answer, without what the user sent: it could be a password."""
    assert isinstance(exc, RequestValidationError)
    issues = [{k: v for k, v in issue.items() if k != "input"} for issue in exc.errors()]
    return JSONResponse({"detail": jsonable_encoder(issues)}, status.HTTP_422_UNPROCESSABLE_CONTENT)


async def not_signed_in(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        {"code": "not_signed_in", "detail": "Sign in first."}, status.HTTP_401_UNAUTHORIZED
    )


async def invalid_credentials(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        {"code": "invalid_credentials", "detail": "Wrong email or password."},
        status.HTTP_401_UNAUTHORIZED,
    )


async def email_taken(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        {"code": "email_taken", "detail": "There is already an account with this email."},
        status.HTTP_409_CONFLICT,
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
    app.add_exception_handler(RequestValidationError, invalid_request)
    app.add_exception_handler(NotSignedInError, not_signed_in)
    app.add_exception_handler(InvalidCredentialsError, invalid_credentials)
    app.add_exception_handler(EmailTakenError, email_taken)
    app.add_exception_handler(AgentNotFoundError, agent_not_found)
    app.add_exception_handler(VersionConflictError, version_conflict)
    app.add_exception_handler(AgentArchivedError, agent_archived)
    app.add_exception_handler(ConversationNotFoundError, conversation_not_found)
    app.add_exception_handler(ConversationBusyError, conversation_busy)
