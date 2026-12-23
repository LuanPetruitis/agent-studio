import asyncio
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.vault import UnreadableSecretError, Vault, create_vault
from app.models import ProviderKey, Workspace
from app.services.provider_keys import (
    InvalidKeyFormatError,
    KeyNotFoundError,
    delete_key,
    list_keys,
    read_key,
    save_key,
)

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("migrated_database")]

FIRST = SecretStr("sk-example-not-a-real-key-1111")
SECOND = SecretStr("sk-example-not-a-real-key-2222")


@pytest.fixture
async def session(migrated_database: None, running_app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with running_app.state.session_factory() as session:
        yield session


@pytest.fixture
def vault() -> Vault:
    return create_vault(get_settings())


@pytest.fixture
async def ana(session: AsyncSession) -> UUID:
    return await create_workspace(session)


@pytest.fixture
async def bob(session: AsyncSession) -> UUID:
    return await create_workspace(session)


async def create_workspace(session: AsyncSession) -> UUID:
    workspace = Workspace(id=uuid4(), name="Test")
    session.add(workspace)
    await session.commit()
    return workspace.id


async def test_saves_reads_and_lists_a_key(session: AsyncSession, vault: Vault, ana: UUID) -> None:
    await save_key(session, vault, ana, "openai", FIRST)

    assert await read_key(session, vault, ana, "openai") == FIRST
    [saved] = await list_keys(session, ana)
    assert (saved.provider, saved.last_four) == ("openai", "1111")
    assert FIRST.get_secret_value() not in repr(saved)


async def test_the_database_never_sees_the_key(
    session: AsyncSession, vault: Vault, ana: UUID
) -> None:
    await save_key(session, vault, ana, "openai", FIRST)

    # The whole row as text, the same thing someone with a copy of the database would see
    row = await session.scalar(text("SELECT provider_keys::text FROM provider_keys"))
    key = FIRST.get_secret_value()
    assert row is not None
    assert "1111" in row
    assert key not in row
    assert key.encode().hex() not in row


async def test_saving_again_replaces_the_key(
    session: AsyncSession, vault: Vault, ana: UUID
) -> None:
    await save_key(session, vault, ana, "openai", FIRST)
    [before] = await list_keys(session, ana)
    await save_key(session, vault, ana, "openai", SECOND)

    assert await read_key(session, vault, ana, "openai") == SECOND
    [after] = await list_keys(session, ana)
    assert after.last_four == "2222"
    assert after.saved_at > before.saved_at


async def test_two_saves_at_the_same_time_do_not_collide(
    running_app: FastAPI, session: AsyncSession, vault: Vault, ana: UUID
) -> None:
    async def save(key: SecretStr) -> None:
        async with running_app.state.session_factory() as own_session:
            await save_key(own_session, vault, ana, "openai", key)

    await asyncio.gather(*(save(key) for key in [FIRST, SECOND] * 4))

    # The key and the 4 characters shown must belong to the same save
    [saved] = await list_keys(session, ana)
    key = await read_key(session, vault, ana, "openai")
    assert key.get_secret_value().endswith(saved.last_four)


async def test_each_user_has_their_own_keys(
    session: AsyncSession, vault: Vault, ana: UUID, bob: UUID
) -> None:
    await save_key(session, vault, ana, "openai", FIRST)

    assert await list_keys(session, bob) == []
    with pytest.raises(KeyNotFoundError):
        await read_key(session, vault, bob, "openai")
    with pytest.raises(KeyNotFoundError):
        await delete_key(session, bob, "openai")

    await save_key(session, vault, bob, "openai", SECOND)
    assert await read_key(session, vault, ana, "openai") == FIRST


async def test_a_key_copied_to_another_user_cannot_be_read(
    session: AsyncSession, vault: Vault, ana: UUID, bob: UUID
) -> None:
    """Someone who can write to the database still cannot spend Ana's money."""
    await save_key(session, vault, ana, "openai", FIRST)
    await save_key(session, vault, bob, "openai", SECOND)
    stolen = await session.scalar(
        select(ProviderKey.encrypted_key).where(ProviderKey.workspace_id == ana)
    )
    await session.execute(
        update(ProviderKey).where(ProviderKey.workspace_id == bob).values(encrypted_key=stolen)
    )

    with pytest.raises(UnreadableSecretError):
        await read_key(session, vault, bob, "openai")


async def test_a_key_moved_to_another_provider_cannot_be_read(
    session: AsyncSession, vault: Vault, ana: UUID
) -> None:
    """Otherwise the key of one company would be sent to another."""
    await save_key(session, vault, ana, "openai", FIRST)
    await session.execute(update(ProviderKey).values(provider="google"))

    with pytest.raises(UnreadableSecretError):
        await read_key(session, vault, ana, "google")


async def test_deletes_only_the_chosen_key(session: AsyncSession, vault: Vault, ana: UUID) -> None:
    await save_key(session, vault, ana, "openai", FIRST)
    await save_key(session, vault, ana, "anthropic", SECOND)

    await delete_key(session, ana, "openai")

    assert [key.provider for key in await list_keys(session, ana)] == ["anthropic"]
    with pytest.raises(KeyNotFoundError):
        await read_key(session, vault, ana, "openai")


async def test_removes_spaces_around_the_key(
    session: AsyncSession, vault: Vault, ana: UUID
) -> None:
    await save_key(session, vault, ana, "openai", SecretStr(f"  {FIRST.get_secret_value()}\n"))

    assert await read_key(session, vault, ana, "openai") == FIRST


@pytest.mark.parametrize(
    "key",
    [
        "",
        "x" * 19,
        "x" * 501,
        "sk-example-with a space-1234",
        "sk-example-with\r\nX-Header: injected",
        "sk-example-com-acentuação-1234",
    ],
)
async def test_refuses_what_cannot_be_a_key(
    session: AsyncSession, vault: Vault, ana: UUID, key: str
) -> None:
    with pytest.raises(InvalidKeyFormatError) as error:
        await save_key(session, vault, ana, "openai", SecretStr(key))

    assert str(error.value) == ""
    assert await session.scalar(select(func.count()).select_from(ProviderKey)) == 0


@pytest.mark.parametrize(
    ("provider", "last_four", "constraint"),
    [
        ("unknown", "1234", "ck_provider_keys_provider_allowed"),
        ("openai", "123", "ck_provider_keys_last_four_length"),
    ],
)
async def test_the_database_refuses_invalid_rows(
    session: AsyncSession, ana: UUID, provider: str, last_four: str, constraint: str
) -> None:
    session.add(
        ProviderKey(workspace_id=ana, provider=provider, encrypted_key=b"x", last_four=last_four)
    )

    with pytest.raises(IntegrityError, match=constraint):
        await session.commit()
