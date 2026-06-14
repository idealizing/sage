"""Audit log service for security events"""
import json
import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta

from sage.core.database import pool


class AuditLogService:
    """Service for audit logging - matches database schema"""

    async def log_event(
        self,
        action: str,
        resource_type: str,
        user_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        knowledge_base_id: Optional[str] = None,
        resource_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        agent_id: Optional[str] = None,
        principal_type: str = "user",
        source: str = "web",
    ) -> str:
        """Log an audit event - matches audit_events table schema (post-stage10).

        New kwargs (stage10 migration):
          - ``agent_id``: external Agent id (mutually exclusive with user_id at the
            application layer; both may be set so the row is searchable by either).
          - ``principal_type``: ``"user"`` (default, JWT) or ``"agent"`` (API key).
          - ``source``: ``"web"`` (default, frontend/REST) / ``"chat"`` (Sage
            Chat) / ``"mcp"`` (external Agent MCP).
        """
        event_id = str(uuid.uuid4())

        async with pool.connection() as conn:
            # details is JSONB; must be a real JSON document, not str(dict).
            # We send the dict and let psycopg's auto-adapt handle it (or
            # explicitly json.dumps if the driver doesn't auto-adapt).
            details_json = json.dumps(details, ensure_ascii=False) if details else None
            await conn.execute(
                """
                INSERT INTO audit_events (
                    id, action, resource_type, user_id, workspace_id, knowledge_base_id,
                    resource_id, details, ip_address, user_agent, created_at,
                    agent_id, principal_type, source
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, NOW(), %s, %s, %s)
                """,
                (event_id, action, resource_type, user_id, workspace_id, knowledge_base_id,
                 resource_id, details_json, ip_address, user_agent,
                 agent_id, principal_type, source)
            )

        return event_id

    async def get_user_audit_trail(
        self,
        user_id: str,
        action: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get audit trail for a user"""
        query = "SELECT id, action, resource_type, user_id, workspace_id, knowledge_base_id, resource_id, details, ip_address, user_agent, created_at FROM audit_events WHERE user_id = %s"
        params = [user_id]

        if action:
            query += " AND action = %s"
            params.append(action)

        if start_date:
            query += " AND created_at >= %s"
            params.append(start_date)

        if end_date:
            query += " AND created_at <= %s"
            params.append(end_date)

        query += " ORDER BY created_at DESC LIMIT %s"
        params.append(limit)

        async with pool.connection() as conn:
            result = await conn.execute(query, params)
            rows = await result.fetchall()

        return [
            {
                "id": str(row[0]),
                "action": row[1],
                "resource_type": row[2],
                "user_id": str(row[3]) if row[3] else None,
                "workspace_id": str(row[4]) if row[4] else None,
                "knowledge_base_id": str(row[5]) if row[5] else None,
                "resource_id": str(row[6]) if row[6] else None,
                "details": row[7],
                "ip_address": row[8],
                "user_agent": row[9],
                "created_at": row[10].isoformat() if row[10] else None
            }
            for row in rows
        ]

    async def get_workspace_audit_trail(
        self,
        workspace_id: str,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get audit trail for a workspace"""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT id, action, resource_type, user_id, workspace_id, knowledge_base_id, resource_id, details, ip_address, user_agent, created_at
                FROM audit_events
                WHERE workspace_id = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (workspace_id, limit)
            )
            rows = await result.fetchall()

        return [
            {
                "id": str(row[0]),
                "action": row[1],
                "resource_type": row[2],
                "user_id": str(row[3]) if row[3] else None,
                "workspace_id": str(row[4]) if row[4] else None,
                "created_at": row[10].isoformat() if row[10] else None
            }
            for row in rows
        ]


# Singleton instance
audit_log_service = AuditLogService()