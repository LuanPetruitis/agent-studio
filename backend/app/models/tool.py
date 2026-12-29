from datetime import datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

AuthKind = Literal["none", "bearer", "header", "query"]


class Integration(Base):
    """An outside API that the agent may call: its address and its token.

    Several tools use the same one, so the token is saved only once.
    """

    __tablename__ = "integrations"
    __table_args__ = (
        # Target of the composite foreign key in Tool
        UniqueConstraint("id", "agent_id", name="uq_integrations_id_agent_id"),
        CheckConstraint(
            "auth_kind IN ('none', 'bearer', 'header', 'query')", name="auth_kind_allowed"
        ),
        CheckConstraint(
            "(auth_kind IN ('header', 'query')) = (auth_name IS NOT NULL)", name="auth_name_matches"
        ),
        CheckConstraint(
            "(auth_kind = 'none') = (encrypted_token IS NULL)", name="token_matches_auth_kind"
        ),
        # Protects against saving the whole token here by mistake
        CheckConstraint("length(token_last_four) = 4", name="token_last_four_length"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    # Without a slash at the end: the path of the tool begins with one
    base_url: Mapped[str] = mapped_column(String(500))
    auth_kind: Mapped[str] = mapped_column(String(10))
    # The name of the header or of the query parameter that carries the token
    auth_name: Mapped[str | None] = mapped_column(String(100))
    # Never loaded by accident. Unreadable without the master key, which is not in the database
    encrypted_token: Mapped[bytes | None] = mapped_column(
        LargeBinary, deferred=True, deferred_raiseload=True
    )
    # NULL also when the token is short: four characters would reveal too much of it
    token_last_four: Mapped[str | None] = mapped_column(String(4))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Tool(Base):
    """One operation of an integration that the model can ask for.

    It belongs to the agent, not to one of its versions.
    """

    __tablename__ = "tools"
    __table_args__ = (
        # The model chooses by name, so two tools cannot share one
        UniqueConstraint("agent_id", "name", name="uq_tools_agent_id_name"),
        # Both columns together: a tool can never use the token of another agent
        ForeignKeyConstraint(
            ["integration_id", "agent_id"],
            ["integrations.id", "integrations.agent_id"],
            name="fk_tools_integration",
            ondelete="CASCADE",
        ),
        CheckConstraint("name ~ '^[a-z][a-z0-9_]{0,63}$'", name="name_format"),
        CheckConstraint("method = 'GET'", name="method_allowed"),
        CheckConstraint("jsonb_typeof(parameters) = 'array'", name="parameters_is_a_list"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))
    integration_id: Mapped[UUID] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(64))
    # Read by the model to decide when to use the tool
    description: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(String(6))
    # May have places for parameters, as in /bookings/{code}
    path: Mapped[str] = mapped_column(String(500))
    parameters: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
