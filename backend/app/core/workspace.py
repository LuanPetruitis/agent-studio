from typing import Annotated
from uuid import UUID

from fastapi import Depends

from app.core.auth import CurrentUserDep


async def get_workspace_id(user: CurrentUserDep) -> UUID:
    """Return the workspace of who is signed in, or refuse the request with 401.

    Every query filters by it, so this is the only door to the data of a user.
    """
    return user.workspace_id


WorkspaceIdDep = Annotated[UUID, Depends(get_workspace_id)]
