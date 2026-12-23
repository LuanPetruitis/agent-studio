from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.auth import SESSION_COOKIE, CurrentUserDep, SessionToken
from app.core.config import Settings, get_settings
from app.core.database import SessionDep
from app.models import User
from app.schemas.auth import Login, SignUp, UserResponse
from app.services import auth as service

router = APIRouter(prefix="/auth", tags=["auth"])

SettingsDep = Annotated[Settings, Depends(get_settings)]


async def sign_in(
    session: SessionDep, response: Response, settings: Settings, user: User
) -> UserResponse:
    """Start a session and put its token in the cookie, never in the body."""
    token = await service.start_session(session, user)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(service.SESSION_LIFETIME.total_seconds()),
        httponly=True,  # out of reach of JavaScript, including an injected one
        samesite="strict",  # not sent in requests that start on other sites
        secure=settings.environment == "production",  # there is no HTTPS on localhost
    )
    return UserResponse.model_validate(user)


@router.post("/signup", status_code=status.HTTP_201_CREATED)
async def sign_up(
    data: SignUp, session: SessionDep, response: Response, settings: SettingsDep
) -> UserResponse:
    """Create an account and sign in."""
    user = await service.sign_up(session, data.email, data.password.get_secret_value())
    return await sign_in(session, response, settings, user)


@router.post("/login")
async def login(
    data: Login, session: SessionDep, response: Response, settings: SettingsDep
) -> UserResponse:
    user = await service.check_credentials(session, data.email, data.password.get_secret_value())
    return await sign_in(session, response, settings, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(session: SessionDep, response: Response, token: SessionToken = None) -> None:
    """End the session on the server too. Works even if it had already ended."""
    if token:
        await service.end_session(session, token)
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="strict")


@router.get("/me")
async def me(user: CurrentUserDep) -> UserResponse:
    return UserResponse.model_validate(user)
