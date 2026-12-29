"""The tools of an agent, and how they are described to the model. Knows nothing about HTTP."""

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Tool
from app.schemas.tool import ToolDefinition, ToolParameter, ToolSave
from app.services.agents import get_agent
from app.services.integrations import get_integration

# Every enabled tool is described to the model in every message, and those tokens are paid
MAX_TOOLS = 30


class ToolNotFoundError(Exception):
    """The agent has no such tool."""


class TooManyToolsError(Exception):
    """The agent already has MAX_TOOLS."""


class DuplicateToolNameError(Exception):
    """The model chooses by name, so two tools cannot share one."""


def _describe(parameter: ToolParameter) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": parameter.type, "description": parameter.description}
    if parameter.type == "date":  # JSON has no dates, only strings that look like one
        schema |= {"type": "string", "format": "date"}
    if parameter.choices is not None:
        schema["enum"] = parameter.choices
    return schema


def define(tool: Tool) -> ToolDefinition:
    """What the model receives: a JSON Schema, the format that every AI provider accepts."""
    parameters = [ToolParameter.model_validate(item) for item in tool.parameters]
    return ToolDefinition(
        name=tool.name,
        description=tool.description,
        input_schema={
            "type": "object",
            "properties": {item.name: _describe(item) for item in parameters},
            "required": [item.name for item in parameters if item.required],
            "additionalProperties": False,
        },
    )


async def _check(
    session: AsyncSession, agent_id: UUID, data: ToolSave, tool_id: UUID | None = None
) -> None:
    await get_integration(session, agent_id, data.integration_id)
    owner = await session.scalar(
        select(Tool.id).where(Tool.agent_id == agent_id, Tool.name == data.name)
    )
    if owner is not None and owner != tool_id:
        raise DuplicateToolNameError


async def add_tool(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID, data: ToolSave
) -> Tool:
    # Lock the agent: two sent together must not pass the limit or have the same name
    await get_agent(session, workspace_id, agent_id, lock=True)
    await _check(session, agent_id, data)
    total = await session.scalar(
        select(func.count()).select_from(Tool).where(Tool.agent_id == agent_id)
    )
    if (total or 0) >= MAX_TOOLS:
        raise TooManyToolsError
    tool = Tool(id=uuid4(), agent_id=agent_id, **data.model_dump())
    session.add(tool)
    await session.commit()
    return tool


async def update_tool(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID, tool_id: UUID, data: ToolSave
) -> Tool:
    await get_agent(session, workspace_id, agent_id, lock=True)
    tool = await session.scalar(select(Tool).where(Tool.id == tool_id, Tool.agent_id == agent_id))
    if tool is None:
        raise ToolNotFoundError
    await _check(session, agent_id, data, tool_id)
    for field, value in data.model_dump().items():
        setattr(tool, field, value)
    await session.commit()
    return tool


async def list_tools(session: AsyncSession, workspace_id: UUID, agent_id: UUID) -> list[Tool]:
    await get_agent(session, workspace_id, agent_id)  # 404 instead of an empty list
    tools = await session.scalars(
        select(Tool).where(Tool.agent_id == agent_id).order_by(Tool.created_at, Tool.id)
    )
    return list(tools)


async def delete_tool(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID, tool_id: UUID
) -> None:
    await get_agent(session, workspace_id, agent_id)
    deleted = await session.scalar(
        delete(Tool).where(Tool.id == tool_id, Tool.agent_id == agent_id).returning(Tool.id)
    )
    await session.commit()
    if deleted is None:
        raise ToolNotFoundError
