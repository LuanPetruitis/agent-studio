from uuid import UUID

from fastapi import APIRouter, status

from app.core.database import SessionDep
from app.core.outbound import OutboundDep
from app.core.vault import VaultDep
from app.core.workspace import WorkspaceIdDep
from app.models import Tool
from app.schemas.tool import ToolResponse, ToolResult, ToolSave, ToolTest
from app.services import tools as service
from app.services.tool_calls import call_tool, prepare_tool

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


@router.post("/{tool_id}/test")
async def test_tool(
    agent_id: UUID,
    tool_id: UUID,
    data: ToolTest,
    session: SessionDep,
    workspace_id: WorkspaceIdDep,
    vault: VaultDep,
    outbound: OutboundDep,
) -> ToolResult:
    """Call the API now, as the model would. A call that failed is also a 200: see `outcome`."""
    tool = await prepare_tool(session, vault, workspace_id, agent_id, tool_id)
    return await call_tool(outbound, tool, data.arguments)
