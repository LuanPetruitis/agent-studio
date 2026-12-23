"""Conversation rules. The model has no memory: the history is sent again on every message."""

import time
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.base import ChatMessage, LLMClient, LLMRequest, LLMResponse
from app.models import Agent, AgentVersion, Conversation, Message
from app.schemas.agent import AgentConfig
from app.services.agents import get_agent
from app.services.prompt import build_system_prompt

# Older messages stay in the database but are not sent, so the cost per message stops growing.
# Must be even: messages are saved in pairs and the first one sent must be from the user.
HISTORY_LIMIT = 40

# If the server dies while answering, the conversation is free again after this time
ANSWER_TIMEOUT = timedelta(minutes=15)


class AgentArchivedError(Exception):
    """An archived agent does not answer, so it cannot spend money either."""


class ConversationNotFoundError(Exception):
    """The conversation does not exist in this workspace."""


class ConversationBusyError(Exception):
    """The previous message is still being answered."""


async def start_conversation(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID
) -> tuple[Conversation, AgentVersion]:
    agent, version = await get_agent(session, workspace_id, agent_id)
    if agent.archived_at is not None:
        raise AgentArchivedError
    conversation = Conversation(id=uuid4(), agent_id=agent.id, agent_version_id=version.id)
    session.add(conversation)
    await session.commit()
    return conversation, version


async def get_conversation(
    session: AsyncSession, workspace_id: UUID, conversation_id: UUID
) -> tuple[Conversation, Agent, AgentVersion]:
    row = (
        await session.execute(
            select(Conversation, Agent, AgentVersion)
            .join(Agent, Agent.id == Conversation.agent_id)
            .join(AgentVersion, AgentVersion.id == Conversation.agent_version_id)
            .where(Conversation.id == conversation_id, Agent.workspace_id == workspace_id)
        )
    ).one_or_none()
    if row is None:
        raise ConversationNotFoundError
    conversation, agent, version = row
    return conversation, agent, version


async def list_messages(
    session: AsyncSession, conversation_id: UUID, *, last: int | None = None
) -> list[Message]:
    """Return the messages in order. The caller must have checked the workspace."""
    newest_first = await session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.position.desc())
        .limit(last)
    )
    return list(newest_first)[::-1]


def build_history(messages: list[Message]) -> list[ChatMessage]:
    """Turn saved messages into what the model reads.

    A refusal has no text, and the API rejects empty messages. Its question leaves too:
    it would probably be refused again.
    """
    history = []
    for question, answer in zip(messages[::2], messages[1::2], strict=True):
        if answer.text.strip():
            history.append(ChatMessage(role="user", text=question.text))
            history.append(ChatMessage(role="assistant", text=answer.text))
    return history


async def claim(session: AsyncSession, conversation_id: UUID) -> datetime:
    """Reserve the conversation. A single UPDATE, so only one of two requests can win."""
    claimed_at: datetime | None = await session.scalar(
        update(Conversation)
        .where(
            Conversation.id == conversation_id,
            or_(
                Conversation.answering_since.is_(None),
                Conversation.answering_since < func.now() - ANSWER_TIMEOUT,
            ),
        )
        .values(answering_since=func.now())
        .returning(Conversation.answering_since)
    )
    await session.commit()
    if claimed_at is None:
        raise ConversationBusyError
    return claimed_at


async def release(session: AsyncSession, conversation_id: UUID, claimed_at: datetime) -> None:
    """Free the conversation, unless the claim expired and now belongs to another request."""
    await session.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id, Conversation.answering_since == claimed_at)
        .values(answering_since=None)
    )


async def save_turn(
    session: AsyncSession,
    conversation_id: UUID,
    claimed_at: datetime,
    text: str,
    response: LLMResponse,
    latency_ms: int,
) -> Message:
    """Save question and answer together, so the history never has one without the other."""
    # Lock the row: if a claim expired, two requests may be saving at the same time
    await session.execute(
        select(Conversation.id).where(Conversation.id == conversation_id).with_for_update()
    )
    last_position = await session.scalar(
        select(func.coalesce(func.max(Message.position), 0)).where(
            Message.conversation_id == conversation_id
        )
    )
    assert last_position is not None
    question = Message(
        id=uuid4(),
        conversation_id=conversation_id,
        position=last_position + 1,
        role="user",
        text=text,
        created_at=claimed_at,
    )
    answer = Message(
        id=uuid4(),
        conversation_id=conversation_id,
        position=last_position + 2,
        role="assistant",
        text=response.text,
        outcome=response.outcome,
        model=response.model,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        cost_usd=response.cost_usd,
        latency_ms=latency_ms,
    )
    session.add_all([question, answer])
    await release(session, conversation_id, claimed_at)
    await session.commit()
    return answer


async def send_message(
    session: AsyncSession, llm: LLMClient, workspace_id: UUID, conversation_id: UUID, text: str
) -> Message:
    _, agent, version = await get_conversation(session, workspace_id, conversation_id)
    if agent.archived_at is not None:
        raise AgentArchivedError
    config = AgentConfig.model_validate(version)

    claimed_at = await claim(session, conversation_id)
    try:
        # Only after the claim: before it, another answer could still be on its way
        saved = await list_messages(session, conversation_id, last=HISTORY_LIMIT)
        # Give the connection back before the slow part: the answer may take a minute, and a
        # few simultaneous chats would leave the whole API without database connections
        await session.close()

        start = time.perf_counter()
        response = await llm.complete(
            LLMRequest(
                model=config.model,
                system=build_system_prompt(agent.name, config),
                messages=[*build_history(saved), ChatMessage(role="user", text=text)],
                effort=config.effort,
                max_tokens=config.max_tokens,
            )
        )
        latency_ms = round((time.perf_counter() - start) * 1000)
        return await save_turn(session, conversation_id, claimed_at, text, response, latency_ms)
    except BaseException:
        # Also covers a cancelled request. Nothing was saved, so the user can just try again.
        await session.rollback()
        await release(session, conversation_id, claimed_at)
        await session.commit()
        raise
