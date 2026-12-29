"""The outside APIs of an agent. Only `open_integration` returns a token, for calling it."""

from uuid import UUID, uuid4

from pydantic import SecretStr
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.core.config import Settings
from app.core.vault import Vault
from app.models import Integration
from app.schemas.tool import IntegrationSave
from app.services.addresses import clean_address, origin_of
from app.services.agents import get_agent

MAX_INTEGRATIONS = 10
MAX_TOKEN_LENGTH = 4_000
# Real tokens are longer. In a short one, the last 4 characters would reveal too much
MIN_LENGTH_TO_SHOW_THE_END = 16


class IntegrationNotFoundError(Exception):
    """The agent has no such integration."""


class TooManyIntegrationsError(Exception):
    """The agent already has MAX_INTEGRATIONS."""


class InvalidTokenError(Exception):
    """It cannot travel in a request. The message never includes what was typed."""


class TokenRequiredError(Exception):
    """There is no token yet, or the saved one was given to another address."""


def _place(integration_id: UUID, base_url: str) -> str:
    """The address is part of it: moved to another server, the token can no longer be read."""
    return f"integration_token:{integration_id}:{origin_of(base_url)}"


def _clean(token: SecretStr) -> str:
    text = token.get_secret_value().strip()  # copying often brings a space or a line break
    # A line break in the middle would let the token create other headers
    if not text or len(text) > MAX_TOKEN_LENGTH or not (text.isascii() and text.isprintable()):
        raise InvalidTokenError
    return text


def _apply(integration: Integration, data: IntegrationSave, base_url: str, vault: Vault) -> None:
    integration.name = data.name
    integration.base_url = base_url
    integration.auth_kind = data.auth_kind
    integration.auth_name = data.auth_name
    if data.auth_kind == "none":
        integration.encrypted_token = None
        integration.token_last_four = None
    elif data.token is not None:
        token = _clean(data.token)
        integration.encrypted_token = vault.encrypt(token, _place(integration.id, base_url))
        long_enough = len(token) >= MIN_LENGTH_TO_SHOW_THE_END
        integration.token_last_four = token[-4:] if long_enough else None


async def add_integration(
    session: AsyncSession,
    vault: Vault,
    settings: Settings,
    workspace_id: UUID,
    agent_id: UUID,
    data: IntegrationSave,
) -> Integration:
    # Lock the agent: two sent together must not pass the limit
    await get_agent(session, workspace_id, agent_id, lock=True)
    base_url = clean_address(data.base_url, settings)
    if data.auth_kind != "none" and data.token is None:
        raise TokenRequiredError
    total = await session.scalar(
        select(func.count()).select_from(Integration).where(Integration.agent_id == agent_id)
    )
    if (total or 0) >= MAX_INTEGRATIONS:
        raise TooManyIntegrationsError

    integration = Integration(id=uuid4(), agent_id=agent_id)
    _apply(integration, data, base_url, vault)
    session.add(integration)
    await session.commit()
    return integration


async def update_integration(
    session: AsyncSession,
    vault: Vault,
    settings: Settings,
    workspace_id: UUID,
    agent_id: UUID,
    integration_id: UUID,
    data: IntegrationSave,
) -> Integration:
    """Replace everything, except the token when none was sent."""
    await get_agent(session, workspace_id, agent_id, lock=True)
    integration = await get_integration(session, agent_id, integration_id)
    base_url = clean_address(data.base_url, settings)
    if data.auth_kind != "none" and data.token is None:
        has_token = integration.auth_kind != "none"
        if not has_token or origin_of(base_url) != origin_of(integration.base_url):
            raise TokenRequiredError
    _apply(integration, data, base_url, vault)
    await session.commit()
    return integration


async def list_integrations(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID
) -> list[Integration]:
    await get_agent(session, workspace_id, agent_id)  # 404 instead of an empty list
    integrations = await session.scalars(
        select(Integration)
        .where(Integration.agent_id == agent_id)
        .order_by(Integration.created_at, Integration.id)
    )
    return list(integrations)


async def get_integration(
    session: AsyncSession, agent_id: UUID, integration_id: UUID
) -> Integration:
    """For callers that already checked who owns the agent."""
    integration = await session.scalar(
        select(Integration).where(
            Integration.id == integration_id, Integration.agent_id == agent_id
        )
    )
    if integration is None:
        raise IntegrationNotFoundError
    return integration


async def delete_integration(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID, integration_id: UUID
) -> None:
    """Its tools go with it: they have nowhere to call."""
    # Lock: a tool being added now must not lose its integration halfway
    await get_agent(session, workspace_id, agent_id, lock=True)
    deleted = await session.scalar(
        delete(Integration)
        .where(Integration.id == integration_id, Integration.agent_id == agent_id)
        .returning(Integration.id)
    )
    await session.commit()
    if deleted is None:
        raise IntegrationNotFoundError


async def open_integration(
    session: AsyncSession, vault: Vault, agent_id: UUID, integration_id: UUID
) -> tuple[Integration, SecretStr | None]:
    """The address and its token, read together so that one always belongs to the other.

    For callers that already checked who owns the agent. None when the API needs no token.
    """
    integration = await session.scalar(
        select(Integration)
        .where(Integration.id == integration_id, Integration.agent_id == agent_id)
        .options(undefer(Integration.encrypted_token))
        .execution_options(populate_existing=True)
    )
    if integration is None:
        raise IntegrationNotFoundError
    if integration.encrypted_token is None:
        return integration, None
    # SecretStr: printing or logging it by accident shows only asterisks
    place = _place(integration.id, integration.base_url)
    return integration, SecretStr(vault.decrypt(integration.encrypted_token, place))
