from app.schemas.agent import NewAgentConfig
from app.services.prompt import build_system_prompt


def test_prompt_contains_every_filled_field() -> None:
    config = NewAgentConfig(
        goal="Track orders", tone="Friendly", language="pt-BR", system_prompt="Never promise dates."
    )

    assert build_system_prompt("Bia", config) == (
        "You are Bia, a virtual assistant.\n\n"
        "<goal>\nTrack orders\n</goal>\n\n"
        "<tone>\nFriendly\n</tone>\n\n"
        "<language>\nAnswer in pt-BR, unless the user writes in another language.\n</language>\n\n"
        "<instructions>\nNever promise dates.\n</instructions>"
    )


def test_empty_fields_leave_no_empty_section() -> None:
    prompt = build_system_prompt("Bia", NewAgentConfig(goal=" ", system_prompt="Help."))

    assert "<goal>" not in prompt
    assert "<tone>" not in prompt
