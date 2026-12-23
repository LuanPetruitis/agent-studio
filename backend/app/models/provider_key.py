from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

Provider = Literal["anthropic", "openai", "google"]


class ProviderKey(Base):
    """The API key of a user in one AI provider. At most one of each."""

    __tablename__ = "provider_keys"
    __table_args__ = (
        CheckConstraint("provider IN ('anthropic', 'openai', 'google')", name="provider_allowed"),
        # Protects against saving the whole key here by mistake
        CheckConstraint("length(last_four) = 4", name="last_four_length"),
    )

    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    provider: Mapped[str] = mapped_column(String(20), primary_key=True)
    # Unreadable without the master key, which is not in the database
    encrypted_key: Mapped[bytes] = mapped_column(LargeBinary)
    # The only part ever shown again, so the user can tell which key it is
    last_four: Mapped[str] = mapped_column(String(4))
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
