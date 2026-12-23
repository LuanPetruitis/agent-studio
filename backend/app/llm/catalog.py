"""The models that an agent can use, and who offers each one."""

from typing import Literal

from app.models.provider_key import Provider

ModelId = Literal[
    "claude-opus-5-6",
    "claude-sonnet-5-6",
    "claude-haiku-5-5",
    "gpt-6.3-astra",
    "gpt-6.2-sol",
    "gpt-6-luna",
    "gemini-4-carbon",
    "gemini-4-neon",
    "gemini-helium",
]

# Written down and not guessed from the name: a wrong guess would send a key to another company
MODEL_PROVIDERS: dict[ModelId, Provider] = {
    "claude-opus-5-6": "anthropic",
    "claude-sonnet-5-6": "anthropic",
    "claude-haiku-5-5": "anthropic",
    "gpt-6.3-astra": "openai",
    "gpt-6.2-sol": "openai",
    "gpt-6-luna": "openai",
    "gemini-4-carbon": "google",
    "gemini-4-neon": "google",
    "gemini-helium": "google",
}
