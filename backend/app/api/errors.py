"""The only place that translates business errors into HTTP answers."""

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.auth import NotSignedInError
from app.core.body_limit import BodyTooLargeError
from app.core.vault import UnreadableSecretError, VaultNotConfiguredError
from app.llm.base import LLMError, LLMUnavailableError, LLMUnreachableError
from app.llm.key_check import (
    KeyRejectedError,
    KeyWithoutPermissionError,
    ProviderUnavailableError,
)
from app.schemas.conversation import ErrorEvent
from app.services.addresses import InsecureAddressError, InvalidAddressError
from app.services.agents import AgentNotFoundError, VersionConflictError
from app.services.auth import EmailTakenError, InvalidCredentialsError
from app.services.conversations import (
    AgentArchivedError,
    ConversationBusyError,
    ConversationNotFoundError,
    MissingProviderKeyError,
)
from app.services.documents import (
    DocumentNotFoundError,
    DuplicateDocumentError,
    FileTooLargeError,
    NotReadYetError,
    TooManyDocumentsError,
)
from app.services.files import EmptyFileError, UnsupportedFileError, WrongContentError
from app.services.integrations import (
    IntegrationNotFoundError,
    InvalidTokenError,
    TokenRequiredError,
    TooManyIntegrationsError,
)
from app.services.provider_keys import InvalidKeyFormatError, KeyNotFoundError
from app.services.tools import DuplicateToolNameError, ToolNotFoundError, TooManyToolsError

# Problems with a provider key: status, code for the screen and explanation.
# A refused key is not a 401: that one means that the user has to sign in again.
KEY_ERRORS: dict[type[Exception], tuple[int, str, str]] = {
    InvalidKeyFormatError: (422, "invalid_key_format", "This does not look like an API key."),
    KeyRejectedError: (422, "key_rejected", "The provider did not accept this key."),
    KeyWithoutPermissionError: (
        422,
        "key_without_permission",
        "The provider knows this key, but it has no permission to list the models.",
    ),
    ProviderUnavailableError: (
        502,
        "provider_unavailable",
        "Could not check the key with the provider. Try again in a moment.",
    ),
    KeyNotFoundError: (404, "key_not_found", "There is no key for this provider."),
    UnreadableSecretError: (
        409,
        "key_unreadable",
        "The saved key can no longer be read. Save it again.",
    ),
    VaultNotConfiguredError: (
        503,
        "vault_not_configured",
        "The server has no master key to protect the keys (VAULT_KEYS).",
    ),
}


# Problems with a file sent by the user: status, code for the screen and explanation
FILE_ERRORS: dict[type[Exception], tuple[int, str, str]] = {
    FileTooLargeError: (413, "file_too_large", "The file must have at most 10 MB."),
    UnsupportedFileError: (415, "unsupported_file", "Only PDF, DOCX, TXT and MD files."),
    EmptyFileError: (422, "empty_file", "The file is empty."),
    WrongContentError: (
        422,
        "wrong_content",
        "The content does not match the extension, or the file is damaged.",
    ),
    NotReadYetError: (409, "not_read_yet", "The document is not ready."),
    TooManyDocumentsError: (409, "too_many_documents", "The agent has too many documents."),
}


# Problems with an integration or a tool: status, code for the screen and explanation
TOOL_ERRORS: dict[type[Exception], tuple[int, str, str]] = {
    InvalidAddressError: (
        422,
        "invalid_address",
        "Use only the address of the API, such as https://api.example.com/v1.",
    ),
    InsecureAddressError: (422, "insecure_address", "The address must begin with https://."),
    InvalidTokenError: (422, "invalid_token", "This does not look like a token."),
    TokenRequiredError: (
        422,
        "token_required",
        "Type the token. A saved one is not sent to another address.",
    ),
    TooManyIntegrationsError: (
        409,
        "too_many_integrations",
        "The agent has too many integrations.",
    ),
    TooManyToolsError: (409, "too_many_tools", "The agent has too many tools."),
    DuplicateToolNameError: (
        409,
        "duplicate_tool_name",
        "The agent already has a tool with this name.",
    ),
    IntegrationNotFoundError: (404, "integration_not_found", "Integration not found."),
    ToolNotFoundError: (404, "tool_not_found", "Tool not found."),
}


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


async def missing_provider_key(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, MissingProviderKeyError)
    return JSONResponse(
        {
            "code": "missing_provider_key",
            "provider": exc.provider,
            "detail": "Save your API key of this provider before talking to the agent.",
        },
        status.HTTP_409_CONFLICT,
    )


async def key_error(_: Request, exc: Exception) -> JSONResponse:
    status_code, code, detail = KEY_ERRORS[type(exc)]
    return JSONResponse({"code": code, "detail": detail}, status_code)


async def body_too_large(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, BodyTooLargeError)
    return JSONResponse({"code": exc.code, "detail": exc.detail}, exc.status_code)


async def file_error(_: Request, exc: Exception) -> JSONResponse:
    status_code, code, detail = FILE_ERRORS[type(exc)]
    return JSONResponse({"code": code, "detail": detail}, status_code)


async def tool_error(_: Request, exc: Exception) -> JSONResponse:
    status_code, code, detail = TOOL_ERRORS[type(exc)]
    return JSONResponse({"code": code, "detail": detail}, status_code)


async def duplicate_document(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DuplicateDocumentError)
    return JSONResponse(
        {
            "code": "duplicate_document",
            "existing_name": exc.existing_name,
            "detail": "The agent already has this file.",
        },
        status.HTTP_409_CONFLICT,
    )


async def document_not_found(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Document not found"}, status.HTTP_404_NOT_FOUND)


def to_error_event(error: LLMError) -> ErrorEvent:
    """Explain a failure to the user, who cannot fix these: the details stay in the log.

    They happen after the answer started with status 200, so they travel as an event.
    """
    match error:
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
    app.add_exception_handler(MissingProviderKeyError, missing_provider_key)
    app.add_exception_handler(BodyTooLargeError, body_too_large)
    app.add_exception_handler(DuplicateDocumentError, duplicate_document)
    app.add_exception_handler(DocumentNotFoundError, document_not_found)
    for error in KEY_ERRORS:
        app.add_exception_handler(error, key_error)
    for error in FILE_ERRORS:
        app.add_exception_handler(error, file_error)
    for error in TOOL_ERRORS:
        app.add_exception_handler(error, tool_error)
