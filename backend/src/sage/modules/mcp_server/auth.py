"""MCP API-key resolution + FastMCP TokenVerifier.

Two layers, both driven by the same DB lookup:

1. **Protocol-level** (runs on EVERY MCP request, including ``initialize``
   and ``list_tools``): :class:`SageApiKeyVerifier` implements
   :class:`mcp.server.auth.provider.TokenVerifier`. FastMCP's
   ``BearerAuthBackend`` calls ``verify_token`` before dispatching the
   request to a tool body; we look up the key hash, check
   ``revoked_at``/``expires_at``/agent status, and return an
   :class:`AccessToken` whose ``client_id`` is the agent id. Rejects
   unknown / revoked / expired / suspended-agent keys with 401.

2. **Tool-level** (runs inside each tool body to build a
   :class:`Principal` for the capability services): ``principal_from_access_token``
   reads ``get_access_token()`` and returns a Principal. This is
   permission/audit metadata — the auth itself has already passed at the
   protocol layer.

Why both layers? FastMCP only invokes tool bodies for ``tools/call``
requests. Protocol operations (``initialize``, ``tools/list``,
``ping``, …) bypass tool bodies entirely. Without the TokenVerifier,
``list_tools`` would expose the 8 tool names to anyone — which is
exactly the security gap that a Phase 2 external-agent demo cannot have.
"""
from __future__ import annotations

import asyncio
import hashlib
import secrets
from datetime import datetime, timezone
from typing import Any, Mapping, Optional

from mcp.server.auth.provider import AccessToken, TokenVerifier

from sage.core.database import pool
from sage.modules.knowledge.services.principal import Principal


# -----------------------------------------------------------------------------
# Key generation
# -----------------------------------------------------------------------------

def generate_api_key() -> tuple[str, str, str]:
    """Generate a new API key.

    Returns ``(plaintext, key_hash, key_prefix)``.

    Shape: ``sage_`` + 32 base64url chars (192 bits entropy) — see ADR in plan.
    The plaintext is returned for one-time display; only the hash is stored.
    """
    plaintext = "sage_" + secrets.token_urlsafe(24)
    key_hash = hash_api_key(plaintext)
    key_prefix = plaintext[:12]
    return plaintext, key_hash, key_prefix


def hash_api_key(plaintext: str) -> str:
    """SHA-256 hex of the plaintext key."""
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


# -----------------------------------------------------------------------------
# Core lookup
# -----------------------------------------------------------------------------

async def lookup_api_key(plaintext: str) -> Optional[dict]:
    """Verify the plaintext key. Returns the row or ``None``.

    On success the row dict has: ``agent_id, owner_user_id, workspace_id,
    agent_status, expires_at, revoked_at``. None of these is sensitive.
    """
    if not plaintext or not plaintext.startswith("sage_"):
        return None
    key_hash = hash_api_key(plaintext)

    async with pool.connection() as conn:
        row = await (await conn.execute(
            """
            SELECT a.id, a.status, a.workspace_id, a.owner_user_id,
                   k.expires_at, k.revoked_at
            FROM agent_api_keys k
            JOIN agents a ON a.id = k.agent_id
            WHERE k.key_hash = %s
            """,
            (key_hash,),
        )).fetchone()

    if not row:
        return None
    agent_id, agent_status, workspace_id, owner_user_id, expires_at, revoked_at = row
    if revoked_at is not None:
        return None
    if expires_at is not None and expires_at < datetime.now(timezone.utc).replace(tzinfo=None):
        return None
    if agent_status != "active":
        return None
    return {
        "agent_id": str(agent_id),
        "owner_user_id": str(owner_user_id),
        "workspace_id": str(workspace_id),
        "agent_status": agent_status,
    }


# -----------------------------------------------------------------------------
# FastMCP TokenVerifier
# -----------------------------------------------------------------------------

class SageApiKeyVerifier(TokenVerifier):
    """Verifies ``Authorization: Bearer sage_<key>`` on every MCP request."""

    async def verify_token(self, token: str) -> AccessToken | None:
        info = await lookup_api_key(token)
        if info is None:
            return None
        # Best-effort last_used_at update (fire-and-forget, like resolve_principal_from_headers).
        asyncio.create_task(_touch_last_used(token))
        return AccessToken(
            token=token,
            client_id=info["agent_id"],
            scopes=[],
        )


async def _touch_last_used(plaintext: str) -> None:
    try:
        key_hash = hash_api_key(plaintext)
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE agent_api_keys SET last_used_at = NOW() WHERE key_hash = %s",
                (key_hash,),
            )
    except Exception as e:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).debug("last_used_at update failed: %s", e)


# -----------------------------------------------------------------------------
# Tool-level principal derivation
# -----------------------------------------------------------------------------

def principal_from_access_token(at: Optional[AccessToken]) -> Optional[Principal]:
    """Build a Principal from the FastMCP-injected access token.

    Returns None if the request is unauthenticated. The TokenVerifier
    should have rejected it upstream, but tools call this defensively.
    """
    if at is None:
        return None
    return Principal(
        type="agent",
        user_id=_lookup_owner_user_id(at.client_id) or "",
        agent_id=at.client_id,
        source="mcp",
    )


def _lookup_owner_user_id(agent_id: str) -> Optional[str]:
    """Synchronous cache lookup. Falls back to None; tools will see empty user_id
    and PermissionService will reject all calls. This is intentionally
    synchronous — we want the cache to be populated ahead of time, and
    we never block on this in a hot path. Replace with a real LRU later
    if the lookup proves too slow in practice."""
    # The tool body should use ``principal_for_tool_body`` (async) below
    # when it needs the bound user_id. The sync helper is reserved for
    # the simple case where the caller only needs the agent_id.
    return None


# In-process LRU cache: agent_id -> (owner_user_id, workspace_id).
# Populated on first hit; refreshed every 60s. Bounded at 1024 entries.
import time as _time
_agent_info_cache: dict[str, tuple[str, str, float]] = {}
_AGENT_CACHE_TTL_S = 60.0
_AGENT_CACHE_MAX = 1024


async def principal_for_tool_body(
    access_token: Optional[AccessToken],
) -> Optional[Principal]:
    """Build a Principal from the FastMCP-injected access token + agent info.

    Adds one extra DB lookup per call (cached in-process). Used by tool
    bodies to get the bound user_id and workspace_id.
    """
    if access_token is None:
        return None
    agent_id = access_token.client_id
    now = _time.time()
    cached = _agent_info_cache.get(agent_id)
    if cached and (now - cached[2]) < _AGENT_CACHE_TTL_S:
        owner_user_id, workspace_id, _ = cached
    else:
        async with pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT owner_user_id, workspace_id, status FROM agents WHERE id = %s",
                (agent_id,),
            )).fetchone()
        if not row or row[2] != "active":
            return None
        owner_user_id = str(row[0])
        workspace_id = str(row[1])
        if len(_agent_info_cache) >= _AGENT_CACHE_MAX:
            # Simple LRU: drop the oldest entry.
            _agent_info_cache.pop(next(iter(_agent_info_cache)))
        _agent_info_cache[agent_id] = (owner_user_id, workspace_id, now)
    return Principal(
        type="agent",
        user_id=owner_user_id,
        agent_id=agent_id,
        source="mcp",
    )
