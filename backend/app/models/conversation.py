from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Conversation(Base):
    """A chat with one agent. It keeps the version it started with until the end."""

    __tablename__ = "conversations"
    __table_args__ = (
        # Both columns together: the version must belong to this same agent. Without
        # CASCADE, an agent that has conversations cannot be deleted, only archived.
        ForeignKeyConstraint(
            ["agent_id", "agent_version_id"],
            ["agent_versions.agent_id", "agent_versions.id"],
            name="fk_conversations_agent_version",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(index=True)
    agent_version_id: Mapped[UUID]
    # Filled while the model is answering, so two answers never overlap
    answering_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Message(Base):
    """One message. Only the agent's messages have a model, tokens, cost and latency."""

    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id", "position", name="uq_messages_conversation_id_position"
        ),
        CheckConstraint("position > 0", name="position_positive"),
        CheckConstraint("role IN ('user', 'assistant')", name="role_allowed"),
        CheckConstraint(
            "outcome IN ('complete', 'truncated', 'refused', 'stopped')", name="outcome_allowed"
        ),
        # num_nulls counts empty columns: all filled for the agent, all empty for the user
        CheckConstraint(
            "num_nulls(outcome, model, latency_ms) = CASE role WHEN 'assistant' THEN 0 ELSE 3 END",
            name="metrics_match_role",
        ),
        # Some providers report it at the start, others only at the end, and some do not count a
        # blocked message: these answers may not have it
        CheckConstraint(
            "CASE role WHEN 'assistant' THEN input_tokens IS NOT NULL "
            "OR outcome IN ('stopped', 'refused') ELSE input_tokens IS NULL END",
            name="input_tokens_known",
        ),
        # Every provider reports it only at the end, so a stopped answer never has it
        CheckConstraint(
            "CASE WHEN outcome = 'refused' THEN true "
            "ELSE (output_tokens IS NULL) = (role = 'user' OR outcome = 'stopped') END",
            name="output_tokens_known",
        ),
        CheckConstraint("role = 'assistant' OR sources = '[]'", name="sources_only_from_agent"),
        CheckConstraint(
            "role = 'assistant' OR tool_calls = '[]'", name="tool_calls_only_from_agent"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conversation_id: Mapped[UUID] = mapped_column(ForeignKey("conversations.id"))
    # Dates can repeat, so the order needs its own column
    position: Mapped[int]
    role: Mapped[str] = mapped_column(String(10))
    text: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(String(10))
    model: Mapped[str | None] = mapped_column(String(100))
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    # NULL on an agent message means unknown price, which is different from free
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 8))
    latency_ms: Mapped[int | None]
    # How long the user waited to see something. NULL when no text arrived.
    first_text_ms: Mapped[int | None]
    # A copy of the excerpts that the answer cites: the document may be deleted or sent again
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    # What the agent asked to other systems before answering, in order
    tool_calls: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
