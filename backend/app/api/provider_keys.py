from fastapi import APIRouter, status

from app.core.database import SessionDep
from app.core.vault import VaultDep
from app.core.workspace import WorkspaceIdDep
from app.llm.key_check import KeyCheckerDep
from app.models.provider_key import Provider
from app.schemas.provider_key import ProviderKeyResponse, ProviderKeySave
from app.services import provider_keys as service

router = APIRouter(prefix="/provider-keys", tags=["provider keys"])


@router.get("")
async def list_keys(session: SessionDep, workspace_id: WorkspaceIdDep) -> list[ProviderKeyResponse]:
    keys = await service.list_keys(session, workspace_id)
    return [ProviderKeyResponse.model_validate(key) for key in keys]


@router.put("/{provider}")
async def save_key(
    provider: Provider,
    data: ProviderKeySave,
    workspace_id: WorkspaceIdDep,
    session: SessionDep,
    vault: VaultDep,
    check: KeyCheckerDep,
) -> ProviderKeyResponse:
    """Save a key that works. If it does not, the previous one stays."""
    saved = await service.add_key(session, vault, check, workspace_id, provider, data.key)
    return ProviderKeyResponse.model_validate(saved)


@router.post("/{provider}/test", status_code=status.HTTP_204_NO_CONTENT)
async def test_key(
    provider: Provider,
    workspace_id: WorkspaceIdDep,
    session: SessionDep,
    vault: VaultDep,
    check: KeyCheckerDep,
) -> None:
    """Ask the provider if the saved key still works."""
    await service.test_key(session, vault, check, workspace_id, provider)


@router.delete("/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_key(provider: Provider, workspace_id: WorkspaceIdDep, session: SessionDep) -> None:
    await service.delete_key(session, workspace_id, provider)
