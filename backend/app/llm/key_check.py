"""Asks a provider if a key works, with a request that costs nothing: listing the models."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Annotated

import httpx2
from anthropic import APIConnectionError, APIStatusError, AsyncAnthropic
from fastapi import Depends, Request
from pydantic import SecretStr

from app.models.provider_key import Provider

logger = logging.getLogger(__name__)

# Less than the 10 seconds that the screen waits, so the user gets an explanation
TIMEOUT_SECONDS = 8.0

# The key goes in a header, never in the address, which ends up in logs along the way
OPENAI_URL = "https://api.openai.com/v1/models"
GOOGLE_URL = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1"


class KeyRejectedError(Exception):
    """The provider does not know this key: wrong, incomplete or revoked."""


class KeyWithoutPermissionError(Exception):
    """The provider knows the key, but it is not allowed to do this."""


class ProviderUnavailableError(Exception):
    """No useful answer, so nothing can be said about the key."""


KeyChecker = Callable[[Provider, SecretStr], Awaitable[None]]


async def _ask(http: httpx2.AsyncClient, provider: Provider, key: str) -> httpx2.Response:
    match provider:
        case "anthropic":
            client = AsyncAnthropic(api_key=key, http_client=http, max_retries=0)
            try:
                return (await client.models.with_raw_response.list(limit=1)).http_response
            except APIStatusError as exc:
                return exc.response
        case "openai":
            return await http.get(OPENAI_URL, headers={"Authorization": f"Bearer {key}"})
        case "google":
            return await http.get(GOOGLE_URL, headers={"x-goog-api-key": key})


async def check_key(http: httpx2.AsyncClient, provider: Provider, key: SecretStr) -> None:
    """Return if the key works, or raise one of the errors above."""
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            response = await _ask(http, provider, key.get_secret_value())
    except (httpx2.HTTPError, APIConnectionError, TimeoutError) as exc:
        logger.warning("Key check: could not reach %s: %s", provider, type(exc).__name__)
        raise ProviderUnavailableError from None

    # The body is never logged nor passed on: OpenAI repeats part of the key in it
    status = response.status_code
    if status == 200:
        return
    # Google says 400 for an unknown key, and also for other mistakes
    if status == 401 or (status == 400 and "API_KEY_INVALID" in response.text):
        raise KeyRejectedError
    if status == 403:
        raise KeyWithoutPermissionError
    logger.warning("Key check: %s answered with status %s", provider, status)
    raise ProviderUnavailableError


def get_key_checker(request: Request) -> KeyChecker:
    async def check(provider: Provider, key: SecretStr) -> None:
        await check_key(request.app.state.http, provider, key)

    return check


KeyCheckerDep = Annotated[KeyChecker, Depends(get_key_checker)]
