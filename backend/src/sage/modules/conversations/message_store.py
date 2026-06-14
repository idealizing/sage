"""Single source of truth for Chat message persistence.

Replaces the legacy citation_service.py. All Chat history is read/written via
chat_messages. session_id is the raw client-generated UUID (NOT UUID5-derived).

Production schema (post-stage9):
  chat_messages(id, session_id UUID, workspace_id, user_id, role, content,
               citations UUID[], tool_calls JSONB, created_at)
"""
import json
import uuid
from typing import Any, Dict, List, Optional

from sage.core.database import pool


class MessageStore:
    """All Chat history flows through here."""

    async def load_recent(
        self,
        *,
        user_id: str,
        workspace_id: str,
        session_id: str,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Return the latest ``limit`` messages of the session, ascending order.

        Implementation: DESC LIMIT n, then reverse in Python so callers get
        chronological order without a second index.
        """
        async with pool.connection() as conn:
            r = await conn.execute(
                """
                SELECT id, role, content, citations, tool_calls, created_at
                FROM chat_messages
                WHERE user_id = %s
                  AND workspace_id = %s
                  AND session_id = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (user_id, workspace_id, session_id, limit),
            )
            rows = list(reversed(await r.fetchall()))

        return [
            {
                "id": str(r[0]),
                "role": r[1],
                "content": r[2] or "",
                "citations": [str(x) for x in (r[3] or [])],
                "tool_calls": r[4],
                "created_at": r[5].isoformat() if r[5] else None,
            }
            for r in rows
        ]

    async def save_user_message(
        self,
        *,
        user_id: str,
        workspace_id: str,
        session_id: str,
        content: str,
        images: Optional[List[str]] = None,
    ) -> str:
        """Persist the user message BEFORE the agent stream starts.

        images are stored inside tool_calls JSONB for round-trip with the
        existing selectSession image-extraction logic.
        """
        message_id = str(uuid.uuid4())
        tool_calls = {"images": images} if images else None
        async with pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO chat_messages
                    (id, session_id, workspace_id, user_id, role,
                     content, citations, tool_calls, created_at)
                VALUES (%s, %s, %s, %s, 'user', %s, '{}'::uuid[], %s::jsonb, NOW())
                """,
                (
                    message_id,
                    session_id,
                    workspace_id,
                    user_id,
                    content,
                    json.dumps(tool_calls) if tool_calls else None,
                ),
            )
        return message_id

    async def save_assistant_message(
        self,
        *,
        user_id: str,
        workspace_id: str,
        session_id: str,
        content: str,
        citations: Optional[List[str]] = None,
        tool_calls: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """Persist the assistant message AFTER the stream completes normally."""
        message_id = str(uuid.uuid4())
        async with pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO chat_messages
                    (id, session_id, workspace_id, user_id, role,
                     content, citations, tool_calls, created_at)
                VALUES (%s, %s, %s, %s, 'assistant', %s, %s::uuid[], %s::jsonb, NOW())
                """,
                (
                    message_id,
                    session_id,
                    workspace_id,
                    user_id,
                    content,
                    list(citations or []),
                    json.dumps(tool_calls) if tool_calls else None,
                ),
            )
        return message_id

    async def list_sessions(
        self,
        *,
        user_id: str,
        workspace_id: str,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Group by session_id, return most-recent first."""
        async with pool.connection() as conn:
            r = await conn.execute(
                """
                SELECT session_id,
                       MIN(content) FILTER (WHERE role = 'user') AS first_user_msg,
                       MAX(created_at) AS last_time,
                       COUNT(*) AS message_count
                FROM chat_messages
                WHERE user_id = %s
                  AND workspace_id = %s
                  AND session_id IS NOT NULL
                GROUP BY session_id
                ORDER BY last_time DESC
                LIMIT %s
                """,
                (user_id, workspace_id, limit),
            )
            rows = await r.fetchall()
        return [
            {
                "session_id": str(r[0]),
                "title": (r[1] or "")[:50],
                "last_time": r[2].isoformat() if r[2] else None,
                "message_count": r[3],
            }
            for r in rows
        ]

    async def delete_session(
        self,
        *,
        user_id: str,
        workspace_id: str,
        session_id: str,
    ) -> int:
        """Hard-delete all messages of a session. Returns row count."""
        async with pool.connection() as conn:
            r = await conn.execute(
                """
                DELETE FROM chat_messages
                WHERE user_id = %s
                  AND workspace_id = %s
                  AND session_id = %s
                """,
                (user_id, workspace_id, session_id),
            )
            return r.rowcount or 0


# Singleton
message_store = MessageStore()