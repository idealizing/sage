"""Agent management schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class AgentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str | None = Field(None, max_length=2000)


class AgentUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    description: str | None = Field(None, max_length=2000)
    status: str | None = Field(None, pattern="^(active|suspended)$")


class AgentResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    owner_user_id: UUID
    status: str
    created_at: datetime
    updated_at: datetime
    knowledge_access: str = "personal"


class AgentListItem(AgentResponse):
    key_count: int = 0
    active_key_count: int = 0
    last_used_at: datetime | None = None


class AgentKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)


class AgentKeyCreateResponse(BaseModel):
    id: UUID
    name: str
    key_prefix: str
    plaintext: str
    created_at: datetime


class AgentKeyListItem(BaseModel):
    id: UUID
    name: str
    key_prefix: str
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime | None
    revoked_at: datetime | None


class AgentDetailResponse(AgentResponse):
    keys: list[AgentKeyListItem] = Field(default_factory=list)


class McpConfigResponse(BaseModel):
    mcp_url: str
    mcp_path: str = "/mcp"
    transport: str = "streamable-http"
    authentication: str = "bearer"
    mcp_url_configured: bool = False
    fallback_url: str | None = None
