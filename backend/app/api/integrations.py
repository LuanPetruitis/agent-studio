from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.core.config import Settings, get_settings
from app.core.database import SessionDep
from app.core.vault import VaultDep
from app.core.workspace import WorkspaceIdDep
from app.schemas.tool import IntegrationResponse, IntegrationSave
from app.services import integrations as service

router = APIRouter(prefix="/agents/{agent_id}/integrations", tags=["integrations"])

SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.post("", status_code=status.HTTP_201_CREATED)
async def add_integration(
    agent_id: UUID,
    data: IntegrationSave,
    workspace_id: WorkspaceIdDep,
    session: SessionDep,
    vault: VaultDep,
    settings: SettingsDep,
) -> IntegrationResponse:
    """An outside API that the tools of this agent can call. The token is saved encrypted."""
    integration = await service.add_integration(
        session, vault, settings, workspace_id, agent_id, data
    )
    return IntegrationResponse.model_validate(integration)


@router.get("")
async def list_integrations(
    agent_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> list[IntegrationResponse]:
    integrations = await service.list_integrations(session, workspace_id, agent_id)
    return [IntegrationResponse.model_validate(integration) for integration in integrations]


@router.put("/{integration_id}")
async def update_integration(
    agent_id: UUID,
    integration_id: UUID,
    data: IntegrationSave,
    workspace_id: WorkspaceIdDep,
    session: SessionDep,
    vault: VaultDep,
    settings: SettingsDep,
) -> IntegrationResponse:
    """Without a token, the saved one stays. Another server needs the token again."""
    integration = await service.update_integration(
        session, vault, settings, workspace_id, agent_id, integration_id, data
    )
    return IntegrationResponse.model_validate(integration)


@router.delete("/{integration_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_integration(
    agent_id: UUID, integration_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> None:
    """Also deletes the tools that use it."""
    await service.delete_integration(session, workspace_id, agent_id, integration_id)
