"""Opens the adapter of a provider with the key of a user."""

from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Annotated

from anyio import CancelScope
from fastapi import Depends
from pydantic import SecretStr

from app.llm.anthropic_client import AnthropicLLM, create_anthropic_client
from app.llm.base import LLMClient
from app.llm.gemini_client import GeminiLLM, create_gemini_client
from app.llm.openai_client import OpenAILLM, create_openai_client
from app.models.provider_key import Provider


@asynccontextmanager
async def connect(provider: Provider, key: SecretStr) -> AsyncGenerator[LLMClient]:
    """Open a client for one answer and close it at the end.

    Not kept for the next message: a removed key stops working at once, and no key stays in
    memory. The price is a new connection to the provider each time.
    """
    secret = key.get_secret_value()
    llm: LLMClient
    match provider:
        case "anthropic":
            anthropic = create_anthropic_client(secret)
            llm, close = AnthropicLLM(anthropic), anthropic.close
        case "openai":
            openai = create_openai_client(secret)
            llm, close = OpenAILLM(openai), openai.close
        case "google":
            google = create_gemini_client(secret)
            llm, close = GeminiLLM(google), google.aio.aclose
    try:
        yield llm
    finally:
        # Shielded: this also runs when the user leaves, and must reach the end
        with CancelScope(shield=True):
            await close()


Connector = Callable[[Provider, SecretStr], AbstractAsyncContextManager[LLMClient]]


def get_connector() -> Connector:
    return connect


ConnectorDep = Annotated[Connector, Depends(get_connector)]
