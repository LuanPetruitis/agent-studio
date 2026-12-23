from typing import Annotated
from uuid import UUID

from fastapi import Depends

# Created by migration 0003
DEFAULT_WORKSPACE_ID = UUID("00000000-0000-0000-0000-000000000001")


def get_workspace_id() -> UUID:
    """Return the workspace of the request. There is no login yet, so it is always the default.

    When login arrives, only this function changes: every query already filters by workspace.
    """
    return DEFAULT_WORKSPACE_ID


WorkspaceIdDep = Annotated[UUID, Depends(get_workspace_id)]
