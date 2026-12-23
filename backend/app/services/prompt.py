from app.schemas.agent import AgentConfig
from app.services.sources import RULES


def build_system_prompt(
    agent_name: str, config: AgentConfig, *, has_documents: bool = False
) -> str:
    """Turn the configuration screen into the text the model reads before the conversation.

    Same input, same text: no dates or random values, which would prevent prompt caching.
    """
    sections = [f"You are {agent_name}, a virtual assistant."]
    if config.goal.strip():
        sections.append(f"<goal>\n{config.goal.strip()}\n</goal>")
    if config.tone.strip():
        sections.append(f"<tone>\n{config.tone.strip()}\n</tone>")
    sections.append(
        f"<language>\nAnswer in {config.language}, unless the user writes in another "
        "language.\n</language>"
    )
    if config.welcome_message.strip():
        # The screen shows it, but a conversation sent to the API must start with the user
        sections.append(
            "<welcome_message>\nThe user has already seen this message from you, right before "
            f"their first one:\n{config.welcome_message.strip()}\n</welcome_message>"
        )
    sections.append(f"<instructions>\n{config.system_prompt.strip()}\n</instructions>")
    if has_documents:
        # At the end, after what the person who created the agent wrote
        sections.append(RULES)
    return "\n\n".join(sections)
