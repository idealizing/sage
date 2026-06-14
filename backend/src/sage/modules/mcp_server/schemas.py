"""Pydantic schemas for the MCP Server management API.

Public shapes (created/locked down):

  - ``AgentCreate`` / ``AgentUpdate`` / ``AgentListItem`` / ``AgentDetailResponse``
  - ``AgentKeyCreate`` / ``AgentKeyCreateResponse`` (one-time plaintext leak)
  - ``AgentKeyListItem`` (no plaintext)
  - ``McpConfigResponse`` (frontend reads MCP URL from here)

The management API is JWT-authenticated (existing ``get_current_user`` /
``get_current_principal``). Only workspace admins/owners can create, update,
or revoke agents within their workspace.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


# =============================================================================
# Agent CRUD
# =============================================================================

class AgentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: Optional[str] = Field(None, max_length=2000)
    workspace_id: UUID
    # None  →  "all active KBs in this workspace" (recommended default).
    # Frontend should normally pass ``knowledge_scope`` instead of this field.
    allowed_kb_ids: Optional[List[UUID]] = Field(
        None,
        description="Restrict to these KBs. Null = all active KBs in workspace.",
    )
    knowledge_scope: Optional[Literal["all", "subset"]] = Field(
        None,
        description=(
            "Preferred over allowed_kb_ids. 'all' = current and future KBs in "
            "workspace; 'subset' = restrict to allowed_kb_ids. Required with "
            "allowed_kb_ids when set to 'subset'."
        ),
    )

    @model_validator(mode="after")
    def _validate_scope(self):
        if self.knowledge_scope == "subset" and not self.allowed_kb_ids:
            raise ValueError("knowledge_scope='subset' requires a non-empty allowed_kb_ids")
        return self


class AgentUpdate(BaseModel):
    """P0 #2: ``knowledge_scope`` is the canonical way to change KB scope.

    - ``knowledge_scope="all"``  → set ``allowed_kb_ids = NULL``
    - ``knowledge_scope="subset"`` → set ``allowed_kb_ids = <allowed_kb_ids>``
    - ``knowledge_scope=None``  → leave KB scope untouched

    For ``subset``, ``allowed_kb_ids`` is required and non-empty.
    """

    name: Optional[str] = Field(None, min_length=1, max_length=120)
    description: Optional[str] = Field(None, max_length=2000)
    status: Optional[str] = Field(None, pattern="^(active|suspended)$")
    knowledge_scope: Optional[Literal["all", "subset"]] = None
    # ``allowed_kb_ids`` is REQUIRED when ``knowledge_scope="subset"`` (see
    # validator). It's ignored when ``knowledge_scope="all"`` or unset.
    allowed_kb_ids: Optional[List[UUID]] = Field(
        None,
        description="Subset of KB ids. Required when knowledge_scope='subset'.",
    )

    @model_validator(mode="after")
    def _validate_scope(self):
        if self.knowledge_scope == "subset":
            if not self.allowed_kb_ids:
                raise ValueError(
                    "knowledge_scope='subset' requires a non-empty allowed_kb_ids"
                )
        return self


class AgentListItem(BaseModel):
    """P0 #1: aggregated Key counters and last_used_at on the list endpoint.

    Avoids the frontend having to N+1 GET /agents/{id} for cards.
    """

    id: UUID
    name: str
    description: Optional[str]
    workspace_id: UUID
    owner_user_id: UUID
    allowed_kb_ids: Optional[List[UUID]]
    status: str
    created_at: datetime
    updated_at: datetime
    key_count: int = Field(
        0, description="Active keys (not revoked, not expired, agent active)"
    )
    active_key_count: int = Field(
        0, description="Alias of key_count — kept for naming clarity in UI"
    )
    last_used_at: Optional[datetime] = Field(
        None, description="MAX(last_used_at) across all keys; null = never used"
    )


class AgentResponse(BaseModel):
    """Detail endpoint body (no aggregation; the detail endpoint embeds keys)."""

    id: UUID
    name: str
    description: Optional[str]
    workspace_id: UUID
    owner_user_id: UUID
    allowed_kb_ids: Optional[List[UUID]]
    status: str
    created_at: datetime
    updated_at: datetime


class AgentDetailResponse(AgentResponse):
    """Adds the list of key summaries (no plaintext)."""

    keys: List["AgentKeyListItem"] = Field(default_factory=list)


# =============================================================================
# API key
# =============================================================================

class AgentKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120, description="Operator label, e.g. 'laptop'")


class AgentKeyCreateResponse(BaseModel):
    """The plaintext API key is included ONCE in this response, never again."""

    id: UUID
    name: str
    key_prefix: str
    plaintext: str = Field(..., description="The full API key. COPY THIS NOW — it will not be shown again.")
    created_at: datetime


class AgentKeyListItem(BaseModel):
    """Returned on list/get. Never carries plaintext."""

    id: UUID
    name: str
    key_prefix: str
    created_at: datetime
    last_used_at: Optional[datetime]
    expires_at: Optional[datetime]
    revoked_at: Optional[datetime]


# =============================================================================
# MCP public config (P0 #4 / P1 #5)
# =============================================================================

class McpConfigResponse(BaseModel):
    """Returned by ``GET /api/v1/sage-mcp/config`` for the frontend.

    The frontend uses ``mcp_url`` for all "copy config" and display purposes.
    When ``mcp_url_configured`` is false, the URL is a fallback derived from
    the request Host header (local dev) and the UI shows a warning.
    """

    mcp_url: str = Field(..., description="URL external agents use to connect to /mcp")
    mcp_path: str = Field("/mcp", description="Path component; included for future flexibility")
    transport: str = Field("streamable-http")
    authentication: str = Field("bearer", description="Auth scheme exposed in copy-config")
    mcp_url_configured: bool = Field(
        False,
        description="True iff MCP_PUBLIC_URL is set; false means we returned a Host-derived fallback",
    )
    fallback_url: Optional[str] = Field(
        None, description="When mcp_url_configured is false, the Host-derived URL we used"
    )


AgentDetailResponse.model_rebuild()
