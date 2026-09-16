"""Structured audit logging without tenant-scope payloads."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from sage.core.database import pool


class AuditLogService:
    async def log_event(
        self,
        *,
        action: str,
        resource_type: str,
        user_id: str | None = None,
        agent_id: str | None = None,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        principal_type: str = "user",
        source: str = "web",
    ) -> str:
        event_id = str(uuid.uuid4())
        payload = json.dumps(details, ensure_ascii=False) if details else None
        async with pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO audit_events (
                    id, user_id, agent_id, principal_type, source, action,
                    resource_type, resource_id, details, ip_address, user_agent, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, NOW())
                """,
                (
                    event_id,
                    user_id,
                    agent_id,
                    principal_type,
                    source,
                    action,
                    resource_type,
                    resource_id,
                    payload,
                    ip_address,
                    user_agent,
                ),
            )
        return event_id

    async def get_user_audit_trail(
        self,
        user_id: str,
        *,
        action: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses = ["user_id = %s"]
        params: list[Any] = [user_id]
        if action:
            clauses.append("action = %s")
            params.append(action)
        if start_date:
            clauses.append("created_at >= %s")
            params.append(start_date)
        if end_date:
            clauses.append("created_at <= %s")
            params.append(end_date)
        params.append(min(max(limit, 1), 500))
        query = f"""
            SELECT id, action, resource_type, user_id, agent_id, resource_id,
                   details, ip_address, user_agent, principal_type, source, created_at
            FROM audit_events
            WHERE {' AND '.join(clauses)}
            ORDER BY created_at DESC
            LIMIT %s
        """
        async with pool.connection() as conn:
            rows = await (await conn.execute(query, params)).fetchall()
        return [
            {
                "id": str(row[0]),
                "action": row[1],
                "resource_type": row[2],
                "user_id": str(row[3]) if row[3] else None,
                "agent_id": str(row[4]) if row[4] else None,
                "resource_id": str(row[5]) if row[5] else None,
                "details": row[6],
                "ip_address": row[7],
                "user_agent": row[8],
                "principal_type": row[9],
                "source": row[10],
                "created_at": row[11].isoformat() if row[11] else None,
            }
            for row in rows
        ]


audit_log_service = AuditLogService()
