"""Refuses changes requested by other sites, which would travel with the user's cookie."""

from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class OriginCheckMiddleware:
    """A second barrier, after the SameSite cookie.

    CORS is not one: it hides the answer from the other site, but the request is still executed.
    Browsers always send Origin in these requests. Without it, the caller is not a browser.
    """

    def __init__(self, app: ASGIApp, allowed: list[str]) -> None:
        self.app = app
        self.allowed = set(allowed)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in SAFE_METHODS:
            headers = Headers(scope=scope)
            origin = headers.get("origin")
            # The second condition is the API's own page, /docs
            if (
                origin is not None
                and origin not in self.allowed
                and urlsplit(origin).netloc != headers.get("host")
            ):
                response = JSONResponse({"detail": "Origin not allowed"}, 403)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
