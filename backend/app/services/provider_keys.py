"""The users' API keys. Only `read_key` returns one, and only for calling the provider."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from pydantic import SecretStr
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.vault import Vault
from app.llm.key_check import KeyChecker
from app.models import ProviderKey
from app.models.provider_key import Provider

# Real keys are much longer. In a short one, the last 4 characters would reveal too much
MIN_KEY_LENGTH = 20
MAX_KEY_LENGTH = 500


class InvalidKeyFormatError(Exception):
    """It cannot be an API key. The message never includes what was typed."""


class KeyNotFoundError(Exception):
    """This workspace has no key for this provider."""


@dataclass(frozen=True)
class SavedKey:
    """What may be shown about a key."""

    provider: str
    last_four: str
    saved_at: datetime


def _place(workspace_id: UUID, provider: str) -> str:
    return f"provider_key:{workspace_id}:{provider}"


def _clean(key: str) -> str:
    key = key.strip()  # copying from a page often brings a space or a line break
    # The key goes in an HTTP header: a line break or an accent in the middle would break it
    valid = key.isascii() and key.isprintable() and " " not in key
    if not valid or not MIN_KEY_LENGTH <= len(key) <= MAX_KEY_LENGTH:
        raise InvalidKeyFormatError
    return key


async def save_key(
    session: AsyncSession, vault: Vault, workspace_id: UUID, provider: Provider, key: SecretStr
) -> SavedKey:
    """Save the key, replacing the previous one of the same provider."""
    clean_key = _clean(key.get_secret_value())
    values = {
        "encrypted_key": vault.encrypt(clean_key, _place(workspace_id, provider)),
        "last_four": clean_key[-4:],
        "saved_at": func.now(),
    }
    # A single command: two saves at the same time cannot collide
    saved_at = await session.scalar(
        insert(ProviderKey)
        .values(workspace_id=workspace_id, provider=provider, **values)
        .on_conflict_do_update(
            index_elements=[ProviderKey.workspace_id, ProviderKey.provider], set_=values
        )
        .returning(ProviderKey.saved_at)
    )
    await session.commit()
    assert saved_at is not None  # one row is always written
    return SavedKey(provider, clean_key[-4:], saved_at)


async def add_key(
    session: AsyncSession,
    vault: Vault,
    check: KeyChecker,
    workspace_id: UUID,
    provider: Provider,
    key: SecretStr,
) -> SavedKey:
    """Save the key only after the provider accepts it. If not, the previous one stays."""
    clean_key = SecretStr(_clean(key.get_secret_value()))
    # Give the connection back: the provider may take seconds, and others need the database
    await session.commit()
    await check(provider, clean_key)
    return await save_key(session, vault, workspace_id, provider, clean_key)


async def test_key(
    session: AsyncSession,
    vault: Vault,
    check: KeyChecker,
    workspace_id: UUID,
    provider: Provider,
) -> None:
    """Ask the provider if the saved key still works. It could have been revoked there."""
    key = await read_key(session, vault, workspace_id, provider)
    await session.commit()  # same reason as in add_key
    await check(provider, key)


async def list_keys(session: AsyncSession, workspace_id: UUID) -> list[SavedKey]:
    """Does not even fetch the encrypted content: it has no use on a list."""
    rows = await session.execute(
        select(ProviderKey.provider, ProviderKey.last_four, ProviderKey.saved_at)
        .where(ProviderKey.workspace_id == workspace_id)
        .order_by(ProviderKey.provider)
    )
    return [SavedKey(row.provider, row.last_four, row.saved_at) for row in rows]


async def read_key(
    session: AsyncSession, vault: Vault, workspace_id: UUID, provider: Provider
) -> SecretStr:
    encrypted = await session.scalar(
        select(ProviderKey.encrypted_key).where(
            ProviderKey.workspace_id == workspace_id, ProviderKey.provider == provider
        )
    )
    if encrypted is None:
        raise KeyNotFoundError
    # SecretStr: printing or logging it by accident shows only asterisks
    return SecretStr(vault.decrypt(encrypted, _place(workspace_id, provider)))


async def delete_key(session: AsyncSession, workspace_id: UUID, provider: Provider) -> None:
    deleted = await session.scalar(
        delete(ProviderKey)
        .where(ProviderKey.workspace_id == workspace_id, ProviderKey.provider == provider)
        .returning(ProviderKey.provider)
    )
    await session.commit()
    if deleted is None:
        raise KeyNotFoundError
