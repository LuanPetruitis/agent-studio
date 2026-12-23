from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

# Created by migration 0003, before login existed. The first account inherits it.
DEFAULT_WORKSPACE_ID = UUID("00000000-0000-0000-0000-000000000001")


class Workspace(Base):
    """Owner of everything else. Isolation between customers starts here."""

    __tablename__ = "workspaces"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
