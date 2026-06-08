"""Audit log service for security events"""
import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from enum import Enum

from db.connection import pool


class AuditEventType(str, Enum):
    """Audit event types"""
    LOGIN = "login"
    LOGOUT = "logout"
    LOGIN_FAILED = "login_failed"
    TOKEN_REFRESH = "token_refresh"
    WORKSPACE_CREATE = "workspace_create"
    WORKSPACE_DELETE = "workspace_delete"
    KB_CREATE = "kb_create"
    KB_DELETE = "kb_delete"
    DOCUMENT_UPLOAD = "document_upload"
    DOCUMENT_DELETE = "document_delete"
    SEARCH = "search"
    CHAT = "chat"
    PERMISSION_DENIED = "permission_denied"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    ADMIN_ACTION = "admin_action"


class AuditLogService:
    """Service for audit logging"""

    async def log_event(
        self,
        event_type: AuditEventType,
        user_id: Optional[str],
        workspace_id: Optional[str] = None,
        knowledge_base_id: Optional[str] = None,
        resource_id: Optional[str] = None,
        action: str = "",
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        success: bool = True
    ) -> str:
        """Log an audit event"""
        event_id = str(uuid.uuid4())

        async with pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO audit_events (
                    id, event_type, user_id, workspace_id, knowledge_base_id,
                    resource_id, action, details, ip_address, user_agent,
                    success, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                """,
                (event_id, event_type.value, user_id, workspace_id, knowledge_base_id,
                 resource_id, action, str(details) if details else None,
                 ip_address, user_agent, success)
            )

        return event_id

    async def get_user_audit_trail(
        self,
        user_id: str,
        event_types: Optional[List[AuditEventType]] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get audit trail for a user"""
        query = "SELECT * FROM audit_events WHERE user_id = %s"
        params = [user_id]

        if event_types:
            query += f" AND event_type = ANY({len(event_types)}%s)"
            params.append([e.value for e in event_types])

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
                "event_type": row[1],
                "user_id": str(row[2]) if row[2] else None,
                "workspace_id": str(row[3]) if row[3] else None,
                "knowledge_base_id": str(row[4]) if row[4] else None,
                "resource_id": str(row[5]) if row[5] else None,
                "action": row[6],
                "details": row[7],
                "ip_address": row[8],
                "user_agent": row[9],
                "success": row[10],
                "created_at": row[11].isoformat() if row[11] else None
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
                SELECT * FROM audit_events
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
                "event_type": row[1],
                "user_id": str(row[2]) if row[2] else None,
                "workspace_id": str(row[3]) if row[3] else None,
                "action": row[6],
                "success": row[10],
                "created_at": row[11].isoformat() if row[11] else None
            }
            for row in rows
        ]

    async def get_failed_login_attempts(
        self,
        hours: int = 24,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get recent failed login attempts"""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT * FROM audit_events
                WHERE event_type = 'login_failed'
                  AND created_at >= NOW() - INTERVAL '%s hours'
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (hours, limit)
            )
            rows = await result.fetchall()

        return [
            {
                "id": str(row[0]),
                "user_id": str(row[2]) if row[2] else None,
                "ip_address": row[8],
                "user_agent": row[9],
                "created_at": row[11].isoformat() if row[11] else None
            }
            for row in rows
        ]


# Singleton instance
audit_log_service = AuditLogService()