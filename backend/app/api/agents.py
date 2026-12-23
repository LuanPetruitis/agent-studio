from uuid import UUID

from fastapi import APIRouter, status

from app.core.database import SessionDep
from app.core.workspace import WorkspaceIdDep
from app.models import Agent, AgentVersion
from app.schemas.agent import (
    AgentConfig,
    AgentCreate,
    AgentResponse,
    AgentSummary,
    AgentUpdate,
    AgentVersionResponse,
)
from app.services import agents as service

router = APIRouter(prefix="/agents", tags=["agents"])


def to_version_response(version: AgentVersion) -> AgentVersionResponse:
    return AgentVersionResponse(
        id=version.id,
        number=version.number,
        created_at=version.created_at,
        config=AgentConfig.model_validate(version),
    )


def to_response(agent: Agent, version: AgentVersion) -> AgentResponse:
    return AgentResponse(
        id=agent.id,
        name=agent.name,
        slug=agent.slug,
        created_at=agent.created_at,
        archived_at=agent.archived_at,
        current_version=to_version_response(version),
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_agent(
    data: AgentCreate, session: SessionDep, workspace_id: WorkspaceIdDep
) -> AgentResponse:
    return to_response(*await service.create_agent(session, workspace_id, data))


@router.get("")
async def list_agents(
    session: SessionDep, workspace_id: WorkspaceIdDep, archived: bool = False
) -> list[AgentSummary]:
    return [
        AgentSummary(
            id=agent.id,
            name=agent.name,
            slug=agent.slug,
            created_at=agent.created_at,
            archived_at=agent.archived_at,
            model=version.model,
            version=version.number,
        )
        for agent, version in await service.list_agents(session, workspace_id, archived=archived)
    ]


@router.get("/{agent_id}")
async def get_agent(
    agent_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> AgentResponse:
    return to_response(*await service.get_agent(session, workspace_id, agent_id))


@router.put("/{agent_id}")
async def update_agent(
    agent_id: UUID, data: AgentUpdate, session: SessionDep, workspace_id: WorkspaceIdDep
) -> AgentResponse:
    return to_response(*await service.update_agent(session, workspace_id, agent_id, data))


@router.post("/{agent_id}/archive")
async def archive_agent(
    agent_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> AgentResponse:
    return to_response(*await service.set_archived(session, workspace_id, agent_id, archived=True))


@router.post("/{agent_id}/unarchive")
async def unarchive_agent(
    agent_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> AgentResponse:
    return to_response(*await service.set_archived(session, workspace_id, agent_id, archived=False))


@router.get("/{agent_id}/versions")
async def list_versions(
    agent_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> list[AgentVersionResponse]:
    versions = await service.list_versions(session, workspace_id, agent_id)
    return [to_version_response(version) for version in versions]
