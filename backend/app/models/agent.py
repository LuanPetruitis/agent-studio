from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Agent(Base):
    """Stable identity of an agent. What changes its behavior lives in AgentVersion."""

    __tablename__ = "agents"
    __table_args__ = (
        UniqueConstraint("workspace_id", "slug", name="uq_agents_workspace_id_slug"),
        CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug_format"),
        # Both columns together: the current version must belong to this same agent.
        # Deferred: agent and first version point to each other, so check only at commit.
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["agent_versions.agent_id", "agent_versions.id"],
            name="fk_agents_current_version",
            deferrable=True,
            initially="DEFERRED",
            use_alter=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id"))
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(80))
    current_version_id: Mapped[UUID]
    # NULL means active. Archiving keeps the history that a DELETE would destroy.
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AgentVersion(Base):
    """Immutable snapshot of the configuration. A database trigger rejects any UPDATE."""

    __tablename__ = "agent_versions"
    __table_args__ = (
        UniqueConstraint("agent_id", "number", name="uq_agent_versions_agent_id_number"),
        # Target of the composite foreign key in Agent
        UniqueConstraint("agent_id", "id", name="uq_agent_versions_agent_id_id"),
        CheckConstraint("number > 0", name="number_positive"),
        CheckConstraint("max_tokens > 0", name="max_tokens_positive"),
        CheckConstraint(
            "effort IN ('low', 'medium', 'high', 'xhigh', 'max')", name="effort_allowed"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))
    number: Mapped[int]

    # Persona
    goal: Mapped[str] = mapped_column(Text)
    tone: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(35))
    welcome_message: Mapped[str] = mapped_column(Text)

    # LLM. The model has no CHECK on purpose: new ones appear often, the API validates it.
    system_prompt: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(100))
    effort: Mapped[str] = mapped_column(String(10))
    max_tokens: Mapped[int]

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
