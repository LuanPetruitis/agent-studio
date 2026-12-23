from uuid import UUID

from fastapi import APIRouter, status

from app.core.database import SessionDep
from app.core.workspace import WorkspaceIdDep
from app.llm.base import LLMDep
from app.models import AgentVersion, Conversation, Message
from app.schemas.conversation import ConversationResponse, MessageCreate, MessageResponse
from app.services import conversations as service

router = APIRouter(tags=["conversations"])


def to_response(
    conversation: Conversation, version: AgentVersion, messages: list[Message]
) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        agent_id=conversation.agent_id,
        agent_version=version.number,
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


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> ConversationResponse:
    conversation, _, version = await service.get_conversation(
        session, workspace_id, conversation_id
    )
    messages = await service.list_messages(session, conversation_id)
    return to_response(conversation, version, messages)


@router.post("/conversations/{conversation_id}/messages", status_code=status.HTTP_201_CREATED)
async def send_message(
    conversation_id: UUID,
    data: MessageCreate,
    session: SessionDep,
    workspace_id: WorkspaceIdDep,
    llm: LLMDep,
) -> MessageResponse:
    """Send a message and return the agent's answer. Costs money: it calls the real model."""
    answer = await service.send_message(session, llm, workspace_id, conversation_id, data.text)
    return MessageResponse.model_validate(answer)
