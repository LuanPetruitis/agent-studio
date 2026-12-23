from uuid import UUID

from fastapi import APIRouter

from app.core.database import SessionDep
from app.core.workspace import WorkspaceIdDep
from app.llm.base import LLMDep
from app.schemas.chat import MessageRequest, ReplyResponse
from app.services import chat as service

router = APIRouter(prefix="/agents", tags=["chat"])


@router.post("/{agent_id}/reply")
async def reply(
    agent_id: UUID,
    data: MessageRequest,
    session: SessionDep,
    workspace_id: WorkspaceIdDep,
    llm: LLMDep,
) -> ReplyResponse:
    """Send one message to the agent. Costs money: it calls the real model."""
    response, version = await service.reply_once(session, llm, workspace_id, agent_id, data.message)
    return ReplyResponse(
        text=response.text,
        outcome=response.outcome,
        model=response.model,
        agent_version=version.number,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
    )
