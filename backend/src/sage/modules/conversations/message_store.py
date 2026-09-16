"""User-scoped chat message persistence."""

from __future__ import annotations

import json
import uuid
from typing import Any

from sage.core.database import pool


class MessageStore:
    async def load_recent(
        self,
        *,
        user_id: str,
        session_id: str,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        async with pool.connection() as conn:
            rows = list(reversed(await (await conn.execute(
                """
                SELECT id, role, content, citations, citation_details,
                       tool_calls, created_at
                FROM chat_messages
                WHERE user_id = %s AND session_id = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (user_id, session_id, limit),
            )).fetchall()))
        return [
            {
                "id": str(row[0]),
                "role": row[1],
                "content": row[2] or "",
                "citations": row[4] or [],
                "tool_calls": row[5],
                "created_at": row[6].isoformat() if row[6] else None,
            }
            for row in rows
        ]

    async def save_user_message(
        self,
        *,
        user_id: str,
        session_id: str,
        content: str,
        images: list[str] | None = None,
    ) -> str:
        message_id = str(uuid.uuid4())
        metadata = json.dumps({"images": images}) if images else None
        async with pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO chat_messages (
                    id, session_id, user_id, role, content, citations,
                    citation_details, tool_calls, created_at
                ) VALUES (
                    %s, %s, %s, 'user', %s, '{}'::uuid[], '[]'::jsonb, %s::jsonb, NOW()
                )
                """,
                (message_id, session_id, user_id, content, metadata),
            )
        return message_id

    async def save_assistant_message(
        self,
        *,
        user_id: str,
        session_id: str,
        content: str,
        citations: list[dict[str, Any]] | None = None,
        tool_calls: list[dict[str, Any]] | None = None,
    ) -> str:
        message_id = str(uuid.uuid4())
        async with pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO chat_messages (
                    id, session_id, user_id, role, content, citations,
                    citation_details, tool_calls, created_at
                ) VALUES (
                    %s, %s, %s, 'assistant', %s, %s::uuid[], %s::jsonb, %s::jsonb, NOW()
                )
                """,
                (
                    message_id, session_id, user_id, content,
                    [citation["chunk_id"] for citation in (citations or [])],
                    json.dumps(citations or [], ensure_ascii=False),
                    json.dumps(tool_calls) if tool_calls else None,
                ),
            )
        return message_id

    async def list_sessions(self, *, user_id: str, limit: int = 100) -> list[dict[str, Any]]:
        async with pool.connection() as conn:
            rows = await (await conn.execute(
                """
                WITH recent AS (
                    SELECT session_id, MAX(created_at) AS last_time, COUNT(*) AS message_count
                    FROM chat_messages
                    WHERE user_id = %s
                    GROUP BY session_id
                    ORDER BY last_time DESC, session_id
                    LIMIT %s
                )
                SELECT recent.session_id, first_message.title, recent.last_time, recent.message_count
                FROM recent
                LEFT JOIN LATERAL (
                    SELECT LEFT(content, 50) AS title
                    FROM chat_messages
                    WHERE user_id = %s AND session_id = recent.session_id AND role = 'user'
                    ORDER BY created_at, id
                    LIMIT 1
                ) first_message ON TRUE
                ORDER BY recent.last_time DESC, recent.session_id
                """,
                (user_id, limit, user_id),
            )).fetchall()
        return [
            {
                "session_id": str(row[0]),
                "title": (row[1] or "新对话")[:50],
                "last_time": row[2].isoformat() if row[2] else None,
                "message_count": int(row[3]),
            }
            for row in rows
        ]

    async def delete_session(self, *, user_id: str, session_id: str) -> int:
        async with pool.connection() as conn:
            result = await conn.execute(
                "DELETE FROM chat_messages WHERE user_id = %s AND session_id = %s",
                (user_id, session_id),
            )
        return result.rowcount or 0


message_store = MessageStore()
