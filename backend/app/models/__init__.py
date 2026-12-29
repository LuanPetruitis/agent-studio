"""Database models. Import every model here so Alembic can detect it."""

from app.models.agent import Agent, AgentVersion
from app.models.base import Base
from app.models.chunk import Chunk
from app.models.conversation import Conversation, Message
from app.models.document import Document
from app.models.provider_key import ProviderKey
from app.models.tool import Integration, Tool
from app.models.user import User, UserSession
from app.models.workspace import DEFAULT_WORKSPACE_ID, Workspace

__all__ = [
    "DEFAULT_WORKSPACE_ID",
    "Agent",
    "AgentVersion",
    "Base",
    "Chunk",
    "Conversation",
    "Document",
    "Integration",
    "Message",
    "ProviderKey",
    "Tool",
    "User",
    "UserSession",
    "Workspace",
]
