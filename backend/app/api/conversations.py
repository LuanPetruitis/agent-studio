from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.api.errors import to_error_event
from app.api.integrations import SettingsDep
from app.core.database import SessionDep
from app.core.outbound import OutboundDep
from app.core.vault import VaultDep
from app.core.workspace import WorkspaceIdDep
from app.llm.base import LLMError, TextDelta
from app.llm.connect import ConnectorDep
from app.models import AgentVersion, Conversation, Message
from app.schemas.conversation import (
    ConversationResponse,
    ConversationSummary,
    MessageCreate,
    MessageResponse,
    TextEvent,
    ToolEvent,
)
from app.services import conversations as service
from app.services.agent_loop import ToolStarted
from app.services.conversations import Answer
from app.services.embeddings import EmbedderDep

router = APIRouter(tags=["conversations"])


def to_response(
    conversation: Conversation, version: AgentVersion, messages: list[Message]
) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        agent_id=conversation.agent_id,
        agent_version=version.number,
        model=version.model,
        welcome_message=version.welcome_message,
        created_at=conversation.created_at,
        messages=[MessageResponse.model_validate(message) for message in messages],
    )


@router.post("/agents/{agent_id}/conversations", status_code=status.HTTP_201_CREATED)
async def start_conversation(
    agent_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> ConversationResponse:
    """Open an empty conversation with the current version of the agent."""
    conversation, version = await service.start_conversation(session, workspace_id, agent_id)
    return to_response(conversation, version, [])


@router.get("/conversations")
async def list_conversations(
    session: SessionDep, workspace_id: WorkspaceIdDep, agent_id: UUID | None = None
) -> list[ConversationSummary]:
    """List the 100 latest conversations, of every agent or of one."""
    return await service.list_conversations(session, workspace_id, agent_id=agent_id)


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> ConversationResponse:
    conversation, _, version = await service.get_conversation(
        session, workspace_id, conversation_id
    )
    messages = await service.list_messages(session, conversation_id)
    return to_response(conversation, version, messages)


async def open_answer(
    conversation_id: UUID,
    data: MessageCreate,
    session: SessionDep,
    workspace_id: WorkspaceIdDep,
    vault: VaultDep,
    connect: ConnectorDep,
    embedder: EmbedderDep,
    outbound: OutboundDep,
    settings: SettingsDep,
) -> AsyncIterator[Answer]:
    """Check everything before the first byte, while a 404 or a 409 is still possible.

    It is a dependency because FastAPI always runs its end, even if the user leaves.
    """
    async with service.open_answer(
        session,
        vault,
        connect,
        embedder,
        outbound,
        settings,
        workspace_id,
        conversation_id,
        data.text,
    ) as answer:
        yield answer


@router.post("/conversations/{conversation_id}/messages", response_class=EventSourceResponse)
async def send_message(
    answer: Annotated[Answer, Depends(open_answer)],
) -> AsyncIterator[ServerSentEvent]:
    """Send a message and stream the answer. Costs money: it calls the real model.

    Events: `text` for each piece and `tool` for each call, then `done` with the saved message,
    whose text replaces the pieces, or `error`. Closing the connection stops the answer.
    """
    try:
        async for event in answer.events():
            if isinstance(event, TextDelta):
                yield ServerSentEvent(event="text", data=TextEvent(text=event.text))
            elif isinstance(event, ToolStarted):
                yield ServerSentEvent(event="tool", data=ToolEvent(name=event.name))
            else:
                yield ServerSentEvent(event="done", data=MessageResponse.model_validate(event))
    except LLMError as exc:
        yield ServerSentEvent(event="error", data=to_error_event(exc))
