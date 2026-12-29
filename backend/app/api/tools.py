from uuid import UUID

from fastapi import APIRouter, status

from app.core.database import SessionDep
from app.core.workspace import WorkspaceIdDep
from app.models import Tool
from app.schemas.tool import ToolResponse, ToolSave
from app.services import tools as service

router = APIRouter(prefix="/agents/{agent_id}/tools", tags=["tools"])


def to_response(tool: Tool) -> ToolResponse:
    return ToolResponse.model_validate(
        {
            "id": tool.id,
            "integration_id": tool.integration_id,
            "name": tool.name,
            "description": tool.description,
            "method": tool.method,
            "path": tool.path,
            "parameters": tool.parameters,
            "enabled": tool.enabled,
            "created_at": tool.created_at,
            "definition": service.define(tool),
        }
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def add_tool(
    agent_id: UUID, data: ToolSave, session: SessionDep, workspace_id: WorkspaceIdDep
) -> ToolResponse:
    """One operation of an integration. `definition` is all that the model will know about it."""
    return to_response(await service.add_tool(session, workspace_id, agent_id, data))


@router.get("")
async def list_tools(
    agent_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> list[ToolResponse]:
    tools = await service.list_tools(session, workspace_id, agent_id)
    return [to_response(tool) for tool in tools]


@router.put("/{tool_id}")
async def update_tool(
    agent_id: UUID,
    tool_id: UUID,
    data: ToolSave,
    session: SessionDep,
    workspace_id: WorkspaceIdDep,
) -> ToolResponse:
    return to_response(await service.update_tool(session, workspace_id, agent_id, tool_id, data))


@router.delete("/{tool_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tool(
    agent_id: UUID, tool_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> None:
    await service.delete_tool(session, workspace_id, agent_id, tool_id)
