from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Agent, AgentVersion, Workspace

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("migrated_database")]


@pytest.fixture
async def session(migrated_database: None, running_app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with running_app.state.session_factory() as session:
        yield session


@pytest.fixture
async def workspace(session: AsyncSession) -> Workspace:
    workspace = Workspace(name="Default")
    session.add(workspace)
    await session.commit()
    return workspace


def build_version(
    agent_id: UUID, number: int = 1, effort: str = "medium", max_tokens: int = 16000
) -> AgentVersion:
    return AgentVersion(
        id=uuid4(),
        agent_id=agent_id,
        number=number,
        goal="Answer questions about orders",
        tone="Friendly",
        language="pt-BR",
        welcome_message="Olá!",
        system_prompt="You are a support agent.",
        model="claude-opus-5-6",
        effort=effort,
        max_tokens=max_tokens,
    )


def build_agent(workspace: Workspace, slug: str = "support") -> tuple[Agent, AgentVersion]:
    agent_id = uuid4()
    version = build_version(agent_id)
    agent = Agent(
        id=agent_id,
        workspace_id=workspace.id,
        name="Support",
        slug=slug,
        current_version_id=version.id,
    )
    return agent, version


async def test_agent_and_first_version_are_saved_together(
    session: AsyncSession, workspace: Workspace
) -> None:
    agent, version = build_agent(workspace)
    session.add_all([agent, version])
    await session.commit()
    session.expunge_all()  # read from the database, not from memory

    saved = await session.get_one(Agent, agent.id)
    assert saved.current_version_id == version.id
    assert saved.archived_at is None
    assert saved.created_at.tzinfo is not None


async def test_agent_without_version_is_rejected(
    session: AsyncSession, workspace: Workspace
) -> None:
    agent, _ = build_agent(workspace)
    session.add(agent)
    await session.flush()  # accepted here: the check is deferred to the commit

    with pytest.raises(IntegrityError, match="fk_agents_current_version"):
        await session.commit()


async def test_current_version_must_belong_to_the_agent(
    session: AsyncSession, workspace: Workspace
) -> None:
    first, first_version = build_agent(workspace, slug="first")
    second, second_version = build_agent(workspace, slug="second")
    session.add_all([first, first_version, second, second_version])
    await session.commit()

    first.current_version_id = second_version.id

    with pytest.raises(IntegrityError, match="fk_agents_current_version"):
        await session.commit()


async def test_version_cannot_be_updated(session: AsyncSession, workspace: Workspace) -> None:
    agent, version = build_agent(workspace)
    session.add_all([agent, version])
    await session.commit()

    with pytest.raises(DBAPIError, match="immutable"):
        await session.execute(update(AgentVersion).values(system_prompt="Changed"))


async def test_version_number_is_unique_per_agent(
    session: AsyncSession, workspace: Workspace
) -> None:
    agent, version = build_agent(workspace)
    session.add_all([agent, version, build_version(agent.id, number=1)])

    with pytest.raises(IntegrityError, match="uq_agent_versions_agent_id_number"):
        await session.commit()


async def test_slug_is_unique_only_inside_the_workspace(
    session: AsyncSession, workspace: Workspace
) -> None:
    other_workspace = Workspace(name="Other")
    session.add(other_workspace)
    await session.commit()
    session.add_all([*build_agent(workspace), *build_agent(other_workspace)])
    await session.commit()

    session.add_all(build_agent(workspace))

    with pytest.raises(IntegrityError, match="uq_agents_workspace_id_slug"):
        await session.commit()


@pytest.mark.parametrize("slug", ["", "With Space", "UPPER", "-start", "end-", "a--b"])
async def test_invalid_slug_is_rejected(
    session: AsyncSession, workspace: Workspace, slug: str
) -> None:
    session.add_all(build_agent(workspace, slug=slug))

    with pytest.raises(IntegrityError, match="ck_agents_slug_format"):
        await session.commit()


@pytest.mark.parametrize(
    ("number", "effort", "max_tokens", "constraint"),
    [
        (0, "medium", 16000, "ck_agent_versions_number_positive"),
        (2, "extreme", 16000, "ck_agent_versions_effort_allowed"),
        (2, "medium", 0, "ck_agent_versions_max_tokens_positive"),
    ],
)
async def test_invalid_version_values_are_rejected(
    session: AsyncSession,
    workspace: Workspace,
    number: int,
    effort: str,
    max_tokens: int,
    constraint: str,
) -> None:
    agent, version = build_agent(workspace)
    invalid = build_version(agent.id, number=number, effort=effort, max_tokens=max_tokens)
    session.add_all([agent, version, invalid])

    with pytest.raises(IntegrityError, match=constraint):
        await session.commit()


async def test_deleting_an_agent_deletes_its_versions(
    session: AsyncSession, workspace: Workspace
) -> None:
    agent, version = build_agent(workspace)
    session.add_all([agent, version])
    await session.commit()

    await session.execute(delete(Agent).where(Agent.id == agent.id))
    await session.commit()

    assert await session.scalar(select(func.count()).select_from(AgentVersion)) == 0
