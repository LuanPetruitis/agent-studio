"""The real SDK and client run here; only the network is replaced."""

import asyncio
import logging
from collections.abc import Callable

import httpx2
import pytest
from pydantic import SecretStr

from app.llm import key_check
from app.llm.key_check import (
    KeyRejectedError,
    KeyWithoutPermissionError,
    ProviderUnavailableError,
    check_key,
)
from app.models.provider_key import Provider

KEY = "sk-example-not-a-real-key-1234"
PROVIDERS: list[Provider] = ["anthropic", "openai", "google"]
every_provider = pytest.mark.parametrize("provider", PROVIDERS)

Handler = Callable[[httpx2.Request], httpx2.Response]


async def check(provider: Provider, handler: Handler) -> None:
    async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as http:
        await check_key(http, provider, SecretStr(KEY))


def answering(status: int, body: object = None) -> Handler:
    return lambda _: httpx2.Response(status, json=body or {"data": [], "models": []})


@pytest.mark.parametrize(
    ("provider", "host", "header", "value"),
    [
        ("anthropic", "api.anthropic.com", "authorization", f"Bearer {KEY}"),
        ("openai", "api.openai.com", "authorization", f"Bearer {KEY}"),
        ("google", "generativelanguage.googleapis.com", "x-goog-api-key", KEY),
    ],
)
async def test_sends_the_key_only_to_its_provider_and_only_in_the_header(
    provider: Provider, host: str, header: str, value: str
) -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, json={"data": [], "models": []})

    await check(provider, handler)

    [request] = requests
    assert (request.method, request.url.scheme, request.url.host) == ("GET", "https", host)
    assert request.url.path.endswith("/models")  # free, unlike asking for an answer
    assert request.headers[header] == value
    assert KEY not in str(request.url)


@every_provider
@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, KeyRejectedError),
        (403, KeyWithoutPermissionError),
        (400, ProviderUnavailableError),
        (302, ProviderUnavailableError),
        (429, ProviderUnavailableError),
        (500, ProviderUnavailableError),
    ],
)
async def test_explains_each_refusal(
    provider: Provider, status: int, error: type[Exception]
) -> None:
    with pytest.raises(error):
        await check(provider, answering(status))


async def test_google_says_400_for_an_unknown_key() -> None:
    # Copied from a real answer
    body = {
        "error": {
            "code": 400,
            "status": "INVALID_ARGUMENT",
            "details": [{"reason": "API_KEY_INVALID", "domain": "googleapis.com"}],
        }
    }

    with pytest.raises(KeyRejectedError):
        await check("google", answering(400, body))


@every_provider
async def test_a_network_failure_says_nothing_about_the_key(provider: Provider) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no route", request=request)

    with pytest.raises(ProviderUnavailableError) as error:
        await check(provider, handler)
    # The original error carries the request, and the request carries the key
    assert error.value.__cause__ is None


@every_provider
async def test_gives_up_on_a_slow_provider(
    provider: Provider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(key_check, "TIMEOUT_SECONDS", 0.05)

    async def handler(_: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(5)
        return httpx2.Response(200)

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as http:
        with pytest.raises(ProviderUnavailableError):
            await check_key(http, provider, SecretStr(KEY))


@every_provider
@pytest.mark.parametrize("status", [401, 403, 500])
async def test_the_key_never_reaches_the_log_or_the_error(
    provider: Provider, status: int, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    with pytest.raises(Exception) as error:
        # OpenAI repeats part of the key in the message
        await check(provider, answering(status, {"error": {"message": f"Incorrect: {KEY}"}}))

    ours = [record.getMessage() for record in caplog.records if record.name.startswith("app.")]
    assert KEY not in " ".join(ours)
    assert str(error.value) == ""
    assert error.value.__cause__ is None
