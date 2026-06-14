"""SQLAlchemy models for the Sage MCP Server.

Mirrors the ``stage10_agents_and_audit`` migration. These models are
advisory — SQL is the source of truth — but they make ``Agent`` / ``AgentApiKey``
ergonomic in management-API handlers.
"""
import uuid
from datetime import datetime

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import declarative_base, relationship

from sage.modules.knowledge.models import Base  # re-use the project's Base


class Agent(Base):
    """A named external agent, bound to a (user, workspace, allowed KBs).

    - ``allowed_kb_ids`` is NULL → "all active KBs in this workspace" (default).
    - Non-NULL → strict list. KBs deleted from the workspace are filtered out
      at query time (defensive intersection in :class:`PermissionService`).
    - ``status='suspended'`` is the soft-delete state.
    """
    __tablename__ = "agents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    owner_user_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_id = Column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    allowed_kb_ids = Column(ARRAY(UUID(as_uuid=True)), nullable=True)
    status = Column(Text, nullable=False, default="active")  # active | suspended
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    api_keys = relationship(
        "AgentApiKey",
        back_populates="agent",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("workspace_id", "name", name="uq_agents_workspace_name"),
        Index("ix_agents_workspace", "workspace_id"),
        Index("ix_agents_owner", "owner_user_id"),
    )


class AgentApiKey(Base):
    """Opaque API key, hashed at rest. Plaintext is shown ONCE at creation.

    - ``key_hash`` is the SHA-256 hex of the plaintext.
    - ``key_prefix`` is the first 8 chars of the plaintext, stored for display
      in management UIs (so an operator can tell keys apart without seeing
      the full secret).
    - ``revoked_at IS NULL`` means live; non-NULL means revoked.
    - ``expires_at IS NULL`` means non-expiring (Phase 2 default).
    """
    __tablename__ = "agent_api_keys"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id = Column(
        UUID(as_uuid=True),
        ForeignKey("agents.id", ondelete="CASCADE"),
        nullable=False,
    )
    key_hash = Column(Text, nullable=False)
    key_prefix = Column(Text, nullable=False)
    name = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    agent = relationship("Agent", back_populates="api_keys")

    __table_args__ = (
        UniqueConstraint("key_hash", name="uq_agent_api_keys_hash"),
        Index(
            "ix_agent_api_keys_agent_live",
            "agent_id",
            postgresql_where=Column("revoked_at").is_(None),
        ),
        Index("ix_agent_api_keys_agent_prefix", "key_prefix"),
    )
