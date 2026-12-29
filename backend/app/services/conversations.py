"""Conversation rules. The model has no memory: the history is sent again on every message."""

import time
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpcore2
from anyio import CancelScope
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.vault import Vault
from app.llm.base import (
    ChatMessage,
    LLMClient,
    LLMRequest,
    LLMResponse,
    LLMStarted,
    TextDelta,
)
from app.llm.catalog import MODEL_PROVIDERS
from app.llm.connect import Connector
from app.models import Agent, AgentVersion, Conversation, Message
from app.models.provider_key import Provider
from app.schemas.agent import AgentConfig
from app.schemas.conversation import ConversationSummary
from app.schemas.tool import ToolResult
from app.services.agent_loop import AgentEvent, RunTool, ToolFinished, ToolStarted, run_agent
from app.services.agents import get_agent
from app.services.embeddings import Embedder
from app.services.prompt import build_system_prompt
from app.services.provider_keys import KeyNotFoundError, read_key
from app.services.sources import (
    Source,
    build_question,
    check_citations,
    find_sources,
    remove_citations,
)
from app.services.tool_calls import call_tool, prepare_tools

# Older messages stay in the database but are not sent, so the cost per message stops growing.
# Must be even: messages are saved in pairs and the first one sent must be from the user.
HISTORY_LIMIT = 40

TITLE_LENGTH = 120

# Of each result, to show later what the agent read. The model read all of it
SAVED_RESULT_LENGTH = 2_000

# The other adapters learn it in the next step
PROVIDERS_WITH_TOOLS: set[Provider] = {"anthropic"}
LIST_LIMIT = 100

# If the server dies while answering, the conversation is free again after this time
ANSWER_TIMEOUT = timedelta(minutes=15)


class AgentArchivedError(Exception):
    """An archived agent does not answer, so it cannot spend money either."""


class ConversationNotFoundError(Exception):
    """The conversation does not exist in this workspace."""


class MissingProviderKeyError(Exception):
    """The user has no key for the provider of this conversation's model."""

    def __init__(self, provider: Provider) -> None:
        super().__init__(provider)
        self.provider = provider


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


async def list_conversations(
    session: AsyncSession, workspace_id: UUID, *, agent_id: UUID | None = None
) -> list[ConversationSummary]:
    """Return the latest conversations, the most recently used first. Empty ones are left out."""
    totals = (
        select(
            Message.conversation_id,
            func.count().label("message_count"),
            func.max(Message.created_at).label("last_message_at"),
        )
        .group_by(Message.conversation_id)
        .subquery()
    )
    query = (
        select(
            Conversation.id,
            Conversation.agent_id,
            Agent.name.label("agent_name"),
            AgentVersion.number.label("agent_version"),
            func.left(Message.text, TITLE_LENGTH).label("title"),
            totals.c.message_count,
            totals.c.last_message_at,
        )
        .join(Agent, Agent.id == Conversation.agent_id)
        .join(AgentVersion, AgentVersion.id == Conversation.agent_version_id)
        .join(totals, totals.c.conversation_id == Conversation.id)
        .join(Message, and_(Message.conversation_id == Conversation.id, Message.position == 1))
        .where(Agent.workspace_id == workspace_id)
        .order_by(totals.c.last_message_at.desc(), Conversation.id)
        .limit(LIST_LIMIT)
    )
    if agent_id is not None:
        query = query.where(Conversation.agent_id == agent_id)
    rows = await session.execute(query)
    return [ConversationSummary.model_validate(row._mapping) for row in rows]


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
        text = remove_citations(answer.text) if answer.sources else answer.text
        if text.strip():
            history.append(ChatMessage(role="user", text=question.text))
            history.append(ChatMessage(role="assistant", text=text))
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


async def save_turn(session: AsyncSession, question: Message, answer: Message) -> None:
    """Save question and answer together, so the history never has one without the other."""
    # Lock the row: if a claim expired, two requests may be saving at the same time
    await session.execute(
        select(Conversation.id).where(Conversation.id == question.conversation_id).with_for_update()
    )
    last_position = await session.scalar(
        select(func.coalesce(func.max(Message.position), 0)).where(
            Message.conversation_id == question.conversation_id
        )
    )
    assert last_position is not None
    question.position = last_position + 1
    answer.position = last_position + 2
    session.add_all([question, answer])


def make_storable(value: Any) -> Any:
    """What a model wrote may have characters that Postgres refuses, and would lose the answer."""
    match value:
        case str():
            return value.replace("\x00", "").encode("utf-8", "replace").decode()
        case dict():
            return {make_storable(key): make_storable(item) for key, item in value.items()}
        case list():
            return [make_storable(item) for item in value]
        case _:
            return value


class Answer:
    """One answer being written. Create it with open_answer, which always calls finish."""

    def __init__(
        self, session: AsyncSession, conversation_id: UUID, claimed_at: datetime, question: str
    ) -> None:
        self._session = session
        self._conversation_id = conversation_id
        self._claimed_at = claimed_at
        self._question = question
        self._stream: AsyncGenerator[AgentEvent] | None = None
        # From here, because the person also waits for the search
        self._start = time.perf_counter()
        self._sources: list[Source] = []
        self._tool_calls: list[dict[str, Any]] = []
        self._started: LLMStarted | None = None
        self._text = ""
        self._first_text_ms: int | None = None
        self._failed = False
        self._closed = False

    def start(
        self, llm: LLMClient, request: LLMRequest, sources: list[Source], run: RunTool
    ) -> None:
        self._sources = sources
        self._stream = run_agent(llm, request, run)

    async def events(self) -> AsyncGenerator[TextDelta | ToolStarted | Message]:
        """Yield each piece of text, each call and, at the end, the saved message."""
        assert self._stream is not None
        try:
            async for event in self._stream:
                match event:
                    case LLMStarted():
                        self._started = event
                    case TextDelta():
                        if self._first_text_ms is None:
                            self._first_text_ms = self._elapsed_ms()
                        self._text += event.text
                        yield event
                    case ToolStarted():
                        yield event
                    case ToolFinished(name, arguments, result):
                        self._tool_calls.append(
                            {
                                "name": make_storable(name),
                                "arguments": make_storable(arguments),
                                "outcome": result.outcome,
                                "status": result.status,
                                "text": result.text[:SAVED_RESULT_LENGTH],
                                "duration_ms": result.duration_ms,
                            }
                        )
                    case LLMResponse():
                        # Shielded: leaving the page now must not lose a complete answer
                        with CancelScope(shield=True):
                            message = await self._save(event)
                        yield message
        except Exception:
            self._failed = True
            raise

    async def finish(self) -> None:
        """Free the conversation. If the user stopped the answer, keep what was written."""
        if self._closed:
            return
        if self._stream is not None:
            await self._stream.aclose()  # the provider stops writing too
        await self._session.rollback()
        if self._started is None or self._failed:
            # Nothing useful to keep: the user can just try again
            await release(self._session, self._conversation_id, self._claimed_at)
            await self._session.commit()
        else:
            await self._save(self._started)

    async def _save(self, result: LLMResponse | LLMStarted) -> Message:
        answer = Message(
            id=uuid4(),
            conversation_id=self._conversation_id,
            role="assistant",
            text=self._text,
            outcome="stopped",
            model=result.model,
            input_tokens=result.input_tokens,
            latency_ms=self._elapsed_ms(),
            first_text_ms=self._first_text_ms,
        )
        if isinstance(result, LLMResponse):
            answer.text = result.text
            answer.outcome = result.outcome
            answer.output_tokens = result.output_tokens
            answer.cost_usd = result.cost_usd
        answer.text, cited = check_citations(
            answer.text, self._sources, finished=answer.outcome == "complete"
        )
        answer.sources = [{**asdict(s), "document_id": str(s.document_id)} for s in cited]
        answer.tool_calls = self._tool_calls
        question = Message(
            id=uuid4(),
            conversation_id=self._conversation_id,
            role="user",
            text=self._question,
            created_at=self._claimed_at,
        )
        await save_turn(self._session, question, answer)
        await release(self._session, self._conversation_id, self._claimed_at)
        await self._session.commit()
        self._closed = True
        return answer

    def _elapsed_ms(self) -> int:
        return round((time.perf_counter() - self._start) * 1000)


@asynccontextmanager
async def open_answer(
    session: AsyncSession,
    vault: Vault,
    connect: Connector,
    embedder: Embedder,
    outbound: httpcore2.AsyncConnectionPool,
    settings: Settings,
    workspace_id: UUID,
    conversation_id: UUID,
    text: str,
) -> AsyncIterator[Answer]:
    """Reserve the conversation and prepare the answer. Leaving the block always frees it."""
    _, agent, version = await get_conversation(session, workspace_id, conversation_id)
    if agent.archived_at is not None:
        raise AgentArchivedError
    config = AgentConfig.model_validate(version)
    provider = MODEL_PROVIDERS[config.model]
    try:
        key = await read_key(session, vault, workspace_id, provider)
    except KeyNotFoundError:
        raise MissingProviderKeyError(provider) from None

    async with connect(provider, key) as llm:
        claimed_at = await claim(session, conversation_id)
        answer = Answer(session, conversation_id, claimed_at, text)
        try:
            # Only after the claim: before it, another answer could still be on its way
            saved = await list_messages(session, conversation_id, last=HISTORY_LIMIT)
            history = build_history(saved)
            sources = await find_sources(
                session,
                embedder,
                workspace_id,
                agent.id,
                text,
                history[-2].text if history else None,
            )
            tools = (
                await prepare_tools(session, vault, agent.id)
                if provider in PROVIDERS_WITH_TOOLS
                else []
            )
            by_name = {tool.definition.name: tool for tool in tools}

            async def run(name: str, arguments: dict[str, Any]) -> ToolResult:
                if name not in by_name:
                    text = "There is no such tool."
                    return ToolResult(outcome="invalid_arguments", status=None, text=text)
                return await call_tool(outbound, by_name[name], arguments)

            question = build_question(text, sources)
            if tools:
                # With the question and not in the system prompt, which must not change every day
                today = datetime.now(settings.timezone).strftime("%A, %Y-%m-%d")
                question = f"<today>{today}</today>\n\n{question}"
            # Give the connection back before the slow part: the answer may take a minute, and a
            # few simultaneous chats would leave the whole API without database connections
            await session.close()
            answer.start(
                llm,
                LLMRequest(
                    model=config.model,
                    system=build_system_prompt(
                        agent.name, config, has_documents=bool(sources), has_tools=bool(tools)
                    ),
                    messages=[*history, ChatMessage(role="user", text=question)],
                    effort=config.effort,
                    max_tokens=config.max_tokens,
                    tools=[tool.definition for tool in tools],
                ),
                sources,
                run,
            )
            yield answer
        finally:
            # Shielded: this also runs when the user leaves, and must reach the end
            with CancelScope(shield=True):
                await answer.finish()
