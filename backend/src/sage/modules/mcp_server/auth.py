"""API-key authentication for the Sage MCP server."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import secrets
import time
from datetime import datetime, timezone

from mcp.server.auth.provider import AccessToken, TokenVerifier

from sage.core.database import pool
from sage.modules.knowledge.services.principal import Principal

logger = logging.getLogger(__name__)
_agent_owner_cache: dict[str, tuple[str, float]] = {}
_CACHE_TTL_SECONDS = 60.0
_CACHE_MAX = 1024


def generate_api_key() -> tuple[str, str, str]:
    plaintext = "sage_" + secrets.token_urlsafe(24)
    return plaintext, hash_api_key(plaintext), plaintext[:12]


def hash_api_key(plaintext: str) -> str:
    return hashlib.sha256(plaintext.encode()).hexdigest()


async def lookup_api_key(plaintext: str) -> dict[str, str] | None:
    if not plaintext.startswith("sage_"):
        return None
    async with pool.connection() as conn:
        row = await (await conn.execute(
            """
            SELECT a.id, a.owner_user_id, a.status, k.expires_at, k.revoked_at
            FROM agent_api_keys k
            JOIN agents a ON a.id = k.agent_id
            WHERE k.key_hash = %s
            """,
            (hash_api_key(plaintext),),
        )).fetchone()
    if not row or row[2] != "active" or row[4] is not None:
        return None
    expires_at = row[3]
    if expires_at is not None:
        now = datetime.now(timezone.utc)
        if expires_at.tzinfo is None:
            now = now.replace(tzinfo=None)
        if expires_at <= now:
            return None
    return {"agent_id": str(row[0]), "owner_user_id": str(row[1])}


class SageApiKeyVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        info = await lookup_api_key(token)
        if not info:
            return None
        asyncio.create_task(_touch_last_used(token))
        return AccessToken(token=token, client_id=info["agent_id"], scopes=[])


async def _touch_last_used(plaintext: str) -> None:
    try:
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE agent_api_keys SET last_used_at = NOW() WHERE key_hash = %s",
                (hash_api_key(plaintext),),
            )
    except Exception:
        logger.debug("could not update agent key last_used_at", exc_info=True)


async def principal_for_tool_body(access_token: AccessToken | None) -> Principal | None:
    if access_token is None:
        return None
    agent_id = access_token.client_id
    cached = _agent_owner_cache.get(agent_id)
    now = time.monotonic()
    if cached and now - cached[1] < _CACHE_TTL_SECONDS:
        owner_user_id = cached[0]
    else:
        async with pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT owner_user_id FROM agents WHERE id = %s AND status = 'active'",
                (agent_id,),
            )).fetchone()
        if not row:
            return None
        owner_user_id = str(row[0])
        if len(_agent_owner_cache) >= _CACHE_MAX:
            oldest = min(_agent_owner_cache, key=lambda key: _agent_owner_cache[key][1])
            _agent_owner_cache.pop(oldest, None)
        _agent_owner_cache[agent_id] = (owner_user_id, now)
    return Principal.agent(agent_id=agent_id, user_id=owner_user_id)
