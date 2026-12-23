"""Agent rules. Knows nothing about HTTP, so jobs and tests can use it too."""

import re
import unicodedata
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Agent, AgentVersion, Workspace
from app.schemas.agent import AgentConfig, AgentCreate, AgentUpdate

SLUG_BASE_LENGTH = 70  # leaves room for a suffix inside the 80 characters of the column


class AgentNotFoundError(Exception):
    """The agent does not exist in this workspace."""


class VersionConflictError(Exception):
    """Someone saved a newer version after the user started editing."""

    def __init__(self, current: int) -> None:
        super().__init__(f"The current version is {current}")
        self.current = current


def slugify(name: str) -> str:
    """Turn "Atenção ao Cliente!" into "atencao-ao-cliente"."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    # names written only with other alphabets or emoji leave nothing behind
    return slug[:SLUG_BASE_LENGTH].strip("-") or "agent"


def next_free_slug(base: str, taken: set[str]) -> str:
    slug, suffix = base, 2
    while slug in taken:
        slug = f"{base}-{suffix}"
        suffix += 1
    return slug


async def create_agent(
    session: AsyncSession, workspace_id: UUID, data: AgentCreate
) -> tuple[Agent, AgentVersion]:
    # Lock the workspace: two agents created at once must not pick the same slug
    await session.execute(
        select(Workspace.id).where(Workspace.id == workspace_id).with_for_update()
    )
    base = slugify(data.name)
    taken = await session.scalars(
        select(Agent.slug).where(Agent.workspace_id == workspace_id, Agent.slug.startswith(base))
    )

    agent_id, version_id = uuid4(), uuid4()
    agent = Agent(
        id=agent_id,
        workspace_id=workspace_id,
        name=data.name,
        slug=next_free_slug(base, set(taken)),
        current_version_id=version_id,
    )
    version = AgentVersion(id=version_id, agent_id=agent_id, number=1, **data.config.model_dump())
    session.add_all([agent, version])
    await session.commit()
    return agent, version


async def list_agents(
    session: AsyncSession, workspace_id: UUID, *, archived: bool
) -> list[tuple[Agent, AgentVersion]]:
    rows = await session.execute(
        select(Agent, AgentVersion)
        .join(AgentVersion, AgentVersion.id == Agent.current_version_id)
        .where(
            Agent.workspace_id == workspace_id,
            Agent.archived_at.is_not(None) if archived else Agent.archived_at.is_(None),
        )
        .order_by(Agent.created_at.desc(), Agent.id)
    )
    return [(agent, version) for agent, version in rows]


async def get_agent(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID, *, lock: bool = False
) -> tuple[Agent, AgentVersion]:
    """Load an agent and its current version. With lock, other writers wait for our commit."""
    query = select(Agent).where(Agent.id == agent_id, Agent.workspace_id == workspace_id)
    if lock:
        query = query.with_for_update()
    agent = await session.scalar(query)
    if agent is None:
        raise AgentNotFoundError

    # A second query on purpose: a JOIN with FOR UPDATE that had to wait would look for the
    # old version of a changed agent and find nothing
    version = await session.get_one(AgentVersion, agent.current_version_id)
    return agent, version


async def update_agent(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID, data: AgentUpdate
) -> tuple[Agent, AgentVersion]:
    """Rename the agent and, if the configuration changed, create a version."""
    agent, version = await get_agent(session, workspace_id, agent_id, lock=True)
    if version.number != data.base_version:
        raise VersionConflictError(current=version.number)

    # The slug stays the same: links to the agent must survive a rename
    agent.name = data.name
    if data.config != AgentConfig.model_validate(version):
        version = AgentVersion(
            id=uuid4(),
            agent_id=agent.id,
            number=version.number + 1,
            **data.config.model_dump(),
        )
        session.add(version)
        agent.current_version_id = version.id
    await session.commit()
    return agent, version


async def set_archived(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID, *, archived: bool
) -> tuple[Agent, AgentVersion]:
    """Archive or restore. Repeating the call changes nothing, not even the original date."""
    agent, version = await get_agent(session, workspace_id, agent_id, lock=True)
    if archived != (agent.archived_at is not None):
        agent.archived_at = datetime.now(UTC) if archived else None
    await session.commit()
    return agent, version


async def list_versions(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID
) -> list[AgentVersion]:
    await get_agent(session, workspace_id, agent_id)  # 404 instead of an empty list
    versions = await session.scalars(
        select(AgentVersion)
        .where(AgentVersion.agent_id == agent_id)
        .order_by(AgentVersion.number.desc())
    )
    return list(versions)
