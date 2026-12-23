"""Accounts and sessions. Knows nothing about cookies or HTTP."""

import hashlib
import secrets
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.passwords import hash_password, needs_new_hash, verify_password
from app.models import DEFAULT_WORKSPACE_ID, User, UserSession, Workspace

SESSION_LIFETIME = timedelta(days=30)


class EmailTakenError(Exception):
    """There is already an account with this email."""


class InvalidCredentialsError(Exception):
    """Wrong email or wrong password. Which one is never revealed."""


def hash_token(token: str) -> bytes:
    """Fast on purpose, unlike a password: nobody can guess 256 random bits."""
    return hashlib.sha256(token.encode()).digest()


async def sign_up(session: AsyncSession, email: str, password: str) -> User:
    """Create an account with its own workspace. The first one inherits the existing data."""
    password_hash = await hash_password(password)

    # Lock the default workspace: two simultaneous first accounts must not both get it
    default_id = await session.scalar(
        select(Workspace.id).where(Workspace.id == DEFAULT_WORKSPACE_ID).with_for_update()
    )
    owner = await session.scalar(select(User.id).where(User.workspace_id == DEFAULT_WORKSPACE_ID))
    if default_id is not None and owner is None:
        workspace_id = default_id
    else:
        workspace_id = uuid4()
        session.add(Workspace(id=workspace_id, name=email[:120]))
        await session.flush()

    user = User(id=uuid4(), workspace_id=workspace_id, email=email, password_hash=password_hash)
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        # The database decides: checking before inserting would leave a gap between the two
        if "uq_users_email" in str(exc.orig):
            raise EmailTakenError from exc
        raise
    return user


async def check_credentials(session: AsyncSession, email: str, password: str) -> User:
    user = await session.scalar(select(User).where(User.email == email))
    # Give the connection back: the hash is slow, and many logins at once would take them all
    await session.commit()
    if not await verify_password(user.password_hash if user else None, password) or user is None:
        raise InvalidCredentialsError
    if needs_new_hash(user.password_hash):
        # The only moment when we have the password to do it
        user.password_hash = await hash_password(password)
        await session.commit()
    return user


async def start_session(session: AsyncSession, user: User) -> str:
    """Return the token of a new session. It exists only here and in the user's browser."""
    await session.execute(
        delete(UserSession).where(
            UserSession.user_id == user.id, UserSession.expires_at <= func.now()
        )
    )
    token = secrets.token_urlsafe(32)
    session.add(
        UserSession(
            token_hash=hash_token(token),
            user_id=user.id,
            # The clock of the database, the same one that will check it
            expires_at=func.now() + SESSION_LIFETIME,
        )
    )
    await session.commit()
    return token


async def find_user(session: AsyncSession, token: str) -> User | None:
    user: User | None = await session.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(UserSession.token_hash == hash_token(token), UserSession.expires_at > func.now())
    )
    return user


async def end_session(session: AsyncSession, token: str) -> None:
    await session.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))
    await session.commit()
