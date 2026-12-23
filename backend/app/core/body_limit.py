"""Refuses requests that are too big, before they fill the memory or the disk."""

import re

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

KILOBYTE = 1024
MEGABYTE = 1024 * KILOBYTE

# The largest JSON we accept, the prompt of an agent, has 50,000 characters
DEFAULT_LIMIT = MEGABYTE
MAX_FILE_BYTES = 10 * MEGABYTE
# The rest is the envelope around the file: separators, name and type
UPLOAD_LIMIT = MAX_FILE_BYTES + 64 * KILOBYTE

UPLOAD_PATH = re.compile(r"/agents/[^/]+/documents")


class BodyTooLargeError(HTTPException):
    """An HTTPException because FastAPI turns any other error in the body into a 400."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(413, detail)
        self.code = code


class BodyLimitMiddleware:
    """FastAPI reads the whole body before checking who sent it, so the limit comes first."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if UPLOAD_PATH.fullmatch(scope["path"]):
            limit = UPLOAD_LIMIT
            error = BodyTooLargeError("file_too_large", "The file must have at most 10 MB.")
        else:
            limit = DEFAULT_LIMIT
            error = BodyTooLargeError("request_too_large", "The request is too large.")
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            # Count what arrives: the size announced in Content-Length may be missing or a lie
            received += len(message.get("body", b""))
            if received > limit:
                raise error
            return message

        await self.app(scope, limited_receive, send)
