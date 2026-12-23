"""The real SDKs run here; only the network is replaced."""

from typing import Any, get_args

import httpx2
import pytest
from pydantic import SecretStr

from app.llm.base import ChatMessage, LLMError, LLMRequest
from app.llm.catalog import MODEL_PROVIDERS, ModelId
from app.llm.connect import connect

# By the name of the model and not by our own table, which is what is being tested
HOSTS = {
    "claude": "api.anthropic.com",
    "gpt": "api.openai.com",
    "gemini": "generativelanguage.googleapis.com",
}
KEY = "example-not-a-real-key"


class Network:
    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self.opened = 0
        self.closed = 0


@pytest.fixture
def network(monkeypatch: pytest.MonkeyPatch) -> Network:
    network = Network()
    original = httpx2.AsyncHTTPTransport.__init__

    def init(self: Any, *args: Any, **kwargs: Any) -> None:
        network.opened += 1
        original(self, *args, **kwargs)

    async def refuse(_: Any, request: httpx2.Request) -> httpx2.Response:
        network.requests.append(request)
        return httpx2.Response(401, json={}, request=request)

    async def close(_: Any) -> None:
        network.closed += 1

    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "__init__", init)
    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", refuse)
    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "aclose", close)
    return network


@pytest.mark.parametrize("model", get_args(ModelId))
async def test_the_key_goes_only_to_its_provider(model: ModelId, network: Network) -> None:
    request = LLMRequest(model, "You are Bia.", [ChatMessage("user", "Hi")], "low", 2_000)

    with pytest.raises(LLMError):
        async with connect(MODEL_PROVIDERS[model], SecretStr(KEY)) as llm:
            async for _ in llm.stream(request):
                pass

    [sent] = network.requests
    assert sent.url.host == HOSTS[model.split("-")[0]]
    assert KEY not in str(sent.url)
    assert any(KEY in value for value in sent.headers.values())
    assert network.closed == network.opened > 0  # no connection is left behind
