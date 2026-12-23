import pytest
from pydantic import ValidationError

from app.schemas.agent import AgentCreate, AgentUpdate
from app.services.agents import next_free_slug, slugify


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Support", "support"),
        ("Atenção ao Cliente!", "atencao-ao-cliente"),
        ("  a -- b  ", "a-b"),
        ("日本", "agent"),
        ("x" * 120, "x" * 70),
        ("x" * 69 + " yz", "x" * 69),  # the cut must not leave a hyphen at the end
    ],
)
def test_slugify(name: str, slug: str) -> None:
    assert slugify(name) == slug


def test_next_free_slug_skips_the_taken_ones() -> None:
    assert next_free_slug("bot", set()) == "bot"
    assert next_free_slug("bot", {"bot", "bot-2", "bot-4"}) == "bot-3"


def test_creation_needs_only_name_and_prompt() -> None:
    agent = AgentCreate.model_validate({"name": " Bot ", "config": {"system_prompt": "Hi"}})

    assert agent.name == "Bot"
    assert agent.config.model == "claude-opus-5-6"
    assert agent.config.effort == "medium"


@pytest.mark.parametrize(
    "change",
    [
        {"model": "gpt-unknown"},
        {"effort": "extreme"},
        {"max_tokens": 1},
        {"system_prompt": ""},
        {"system_prompt": " \n "},
        {"system_prompt": "null \x00 character"},
        {"sistem_prompt": "misspelled field"},
    ],
)
def test_invalid_config_is_rejected(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        AgentCreate.model_validate({"name": "Bot", "config": {"system_prompt": "Hi", **change}})


def test_update_requires_every_config_field() -> None:
    with pytest.raises(ValidationError) as error:
        AgentUpdate.model_validate(
            {"name": "Bot", "base_version": 1, "config": {"system_prompt": "Hi"}}
        )

    missing = {item["loc"][-1] for item in error.value.errors() if item["type"] == "missing"}
    assert missing == {
        "goal", "tone", "language", "welcome_message", "model", "effort", "max_tokens",
    }  # fmt: skip


@pytest.mark.parametrize("name", ["", "   ", "x" * 121, "null \x00 character"])
def test_invalid_name_is_rejected(name: str) -> None:
    with pytest.raises(ValidationError):
        AgentCreate.model_validate({"name": name, "config": {"system_prompt": "Hi"}})
