from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.base import ChatMessage, LLMClient, LLMRequest, LLMResponse
from app.models import AgentVersion
from app.schemas.agent import AgentConfig
from app.services.agents import get_agent
from app.services.prompt import build_system_prompt


class AgentArchivedError(Exception):
    """An archived agent does not answer, so it cannot spend money either."""


async def reply_once(
    session: AsyncSession, llm: LLMClient, workspace_id: UUID, agent_id: UUID, message: str
) -> tuple[LLMResponse, AgentVersion]:
    """Answer a single message, without memory of previous ones."""
    agent, version = await get_agent(session, workspace_id, agent_id)
    if agent.archived_at is not None:
        raise AgentArchivedError
    config = AgentConfig.model_validate(version)

    # Give the connection back before the slow part: the answer may take a minute, and a few
    # simultaneous chats would leave the whole API without database connections
    await session.close()

    response = await llm.complete(
        LLMRequest(
            model=config.model,
            system=build_system_prompt(agent.name, config),
            messages=[ChatMessage(role="user", text=message)],
            effort=config.effort,
            max_tokens=config.max_tokens,
        )
    )
    return response, version
