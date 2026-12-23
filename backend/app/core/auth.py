"""Tells who is making the request, from the session cookie."""

from typing import Annotated

from fastapi import Cookie, Depends

from app.core.database import SessionDep
from app.models import User
from app.services import auth as service

SESSION_COOKIE = "session"

SessionToken = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]


class NotSignedInError(Exception):
    """No session, or one that expired or was ended."""


async def get_current_user(session: SessionDep, token: SessionToken = None) -> User:
    user = await service.find_user(session, token) if token else None
    if user is None:
        raise NotSignedInError
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]
