"""Owner-scoped Agent and API-key business operations."""

from __future__ import annotations

import uuid

from psycopg.errors import UniqueViolation

from sage.core.database import pool
from sage.modules.mcp_server import auth as mcp_auth
from sage.modules.mcp_server.schemas import (
    AgentCreate,
    AgentDetailResponse,
    AgentKeyCreate,
    AgentKeyCreateResponse,
    AgentKeyListItem,
    AgentListItem,
    AgentResponse,
    AgentUpdate,
)


class AgentNotFound(Exception):
    pass


class AgentConflict(Exception):
    pass


class NoAgentChanges(Exception):
    pass


def _agent(row: tuple[object, ...]) -> AgentResponse:
    return AgentResponse(
        id=row[0],
        name=str(row[1]),
        description=row[2],
        owner_user_id=row[3],
        status=str(row[4]),
        created_at=row[5],
        updated_at=row[6],
    )


def _key(row: tuple[object, ...]) -> AgentKeyListItem:
    return AgentKeyListItem(
        id=row[0],
        name=str(row[1]),
        key_prefix=str(row[2]),
        created_at=row[3],
        last_used_at=row[4],
        expires_at=row[5],
        revoked_at=row[6],
    )


class AgentService:
    async def create(self, owner_user_id: str, payload: AgentCreate) -> AgentResponse:
        try:
            async with pool.connection() as conn:
                row = await (await conn.execute(
                    """
                    INSERT INTO agents (
                        id, owner_user_id, name, description, status, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, 'active', NOW(), NOW())
                    RETURNING id, name, description, owner_user_id, status, created_at, updated_at
                    """,
                    (uuid.uuid4(), owner_user_id, payload.name.strip(), payload.description),
                )).fetchone()
        except UniqueViolation as exc:
            raise AgentConflict("duplicate agent name") from exc
        return _agent(row)

    async def list(self, owner_user_id: str) -> list[AgentListItem]:
        async with pool.connection() as conn:
            rows = await (await conn.execute(
                """
                SELECT a.id, a.name, a.description, a.owner_user_id, a.status,
                       a.created_at, a.updated_at,
                       COUNT(k.id) FILTER (
                           WHERE k.revoked_at IS NULL
                             AND (k.expires_at IS NULL OR k.expires_at > NOW())
                       ) AS key_count,
                       MAX(k.last_used_at) AS last_used_at
                FROM agents a
                LEFT JOIN agent_api_keys k ON k.agent_id = a.id
                WHERE a.owner_user_id = %s
                GROUP BY a.id
                ORDER BY a.created_at DESC
                """,
                (owner_user_id,),
            )).fetchall()
        return [
            AgentListItem(
                **_agent(tuple(row[:7])).model_dump(),
                key_count=int(row[7]),
                active_key_count=int(row[7]),
                last_used_at=row[8],
            )
            for row in rows
        ]

    async def get(self, owner_user_id: str, agent_id: str) -> AgentDetailResponse:
        async with pool.connection() as conn:
            row = await (await conn.execute(
                """
                SELECT id, name, description, owner_user_id, status, created_at, updated_at
                FROM agents WHERE id = %s AND owner_user_id = %s
                """,
                (agent_id, owner_user_id),
            )).fetchone()
            if not row:
                raise AgentNotFound
            key_rows = await (await conn.execute(
                """
                SELECT id, name, key_prefix, created_at, last_used_at, expires_at, revoked_at
                FROM agent_api_keys WHERE agent_id = %s ORDER BY created_at DESC
                """,
                (agent_id,),
            )).fetchall()
        return AgentDetailResponse(
            **_agent(row).model_dump(),
            keys=[_key(key_row) for key_row in key_rows],
        )

    async def update(
        self,
        owner_user_id: str,
        agent_id: str,
        payload: AgentUpdate,
    ) -> AgentResponse:
        assignments: list[str] = []
        values: list[object] = []
        if "name" in payload.model_fields_set and payload.name is not None:
            assignments.append("name = %s")
            values.append(payload.name.strip())
        if "description" in payload.model_fields_set:
            assignments.append("description = %s")
            values.append(payload.description)
        if "status" in payload.model_fields_set and payload.status is not None:
            assignments.append("status = %s")
            values.append(payload.status)
        if not assignments:
            raise NoAgentChanges
        assignments.append("updated_at = NOW()")
        try:
            async with pool.connection() as conn:
                row = await (await conn.execute(
                    f"""
                    UPDATE agents SET {', '.join(assignments)}
                    WHERE id = %s AND owner_user_id = %s
                    RETURNING id, name, description, owner_user_id, status, created_at, updated_at
                    """,
                    [*values, agent_id, owner_user_id],
                )).fetchone()
        except UniqueViolation as exc:
            raise AgentConflict("duplicate agent name") from exc
        if not row:
            raise AgentNotFound
        return _agent(row)

    async def suspend(self, owner_user_id: str, agent_id: str) -> None:
        async with pool.connection() as conn:
            async with conn.transaction():
                row = await (await conn.execute(
                    """
                    UPDATE agents SET status = 'suspended', updated_at = NOW()
                    WHERE id = %s AND owner_user_id = %s
                    RETURNING id
                    """,
                    (agent_id, owner_user_id),
                )).fetchone()
                if not row:
                    raise AgentNotFound
                await conn.execute(
                    """
                    UPDATE agent_api_keys SET revoked_at = NOW()
                    WHERE agent_id = %s AND revoked_at IS NULL
                    """,
                    (agent_id,),
                )

    async def create_key(
        self,
        owner_user_id: str,
        agent_id: str,
        payload: AgentKeyCreate,
    ) -> AgentKeyCreateResponse:
        plaintext, key_hash, key_prefix = mcp_auth.generate_api_key()
        async with pool.connection() as conn:
            async with conn.transaction():
                owner = await (await conn.execute(
                    """
                    SELECT 1 FROM agents
                    WHERE id = %s AND owner_user_id = %s AND status = 'active'
                    FOR UPDATE
                    """,
                    (agent_id, owner_user_id),
                )).fetchone()
                if not owner:
                    raise AgentNotFound
                row = await (await conn.execute(
                    """
                    INSERT INTO agent_api_keys (id, agent_id, name, key_prefix, key_hash, created_at)
                    VALUES (%s, %s, %s, %s, %s, NOW())
                    RETURNING id, name, key_prefix, created_at
                    """,
                    (uuid.uuid4(), agent_id, payload.name, key_prefix, key_hash),
                )).fetchone()
        return AgentKeyCreateResponse(
            id=row[0], name=row[1], key_prefix=row[2], plaintext=plaintext, created_at=row[3]
        )

    async def list_keys(self, owner_user_id: str, agent_id: str) -> list[AgentKeyListItem]:
        async with pool.connection() as conn:
            owner = await (await conn.execute(
                "SELECT 1 FROM agents WHERE id = %s AND owner_user_id = %s",
                (agent_id, owner_user_id),
            )).fetchone()
            if not owner:
                raise AgentNotFound
            rows = await (await conn.execute(
                """
                SELECT id, name, key_prefix, created_at, last_used_at, expires_at, revoked_at
                FROM agent_api_keys WHERE agent_id = %s ORDER BY created_at DESC
                """,
                (agent_id,),
            )).fetchall()
        return [_key(row) for row in rows]

    async def revoke_key(self, owner_user_id: str, key_id: str) -> None:
        async with pool.connection() as conn:
            row = await (await conn.execute(
                """
                UPDATE agent_api_keys k
                SET revoked_at = NOW()
                FROM agents a
                WHERE k.id = %s AND a.id = k.agent_id AND a.owner_user_id = %s
                RETURNING k.id
                """,
                (key_id, owner_user_id),
            )).fetchone()
        if not row:
            raise AgentNotFound


agent_service = AgentService()
