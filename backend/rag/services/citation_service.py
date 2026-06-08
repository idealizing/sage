"""Chat service with RAG integration and citations"""
import json
import uuid
from typing import List, Dict, Any, Optional, AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime

from db.connection import pool


@dataclass
class Citation:
    """Citation from RAG retrieval"""
    chunk_id: str
    document_id: str
    knowledge_base_id: str
    content: str
    page_start: int
    page_end: int
    score: float
    search_type: str


@dataclass
class ChatMessage:
    """Chat message with citations"""
    id: str
    role: str
    content: str
    citations: List[Citation] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)


class CitationService:
    """Service for managing citations in chat"""

    async def save_message(
        self,
        session_id: str,
        role: str,
        content: str,
        citations: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """Save chat message with citations"""
        message_id = str(uuid.uuid4())

        async with pool.connection() as conn:
            # Save message
            await conn.execute(
                """
                INSERT INTO chat_messages
                (id, session_id, role, content, created_at)
                VALUES (%s, %s, %s, %s, NOW())
                """,
                (message_id, session_id, role, content)
            )

            # Save citations
            if citations:
                for citation in citations:
                    await conn.execute(
                        """
                        INSERT INTO citations
                        (id, message_id, chunk_id, document_id, knowledge_base_id,
                         content, page_start, page_end, score, search_type)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (str(uuid.uuid4()), message_id,
                         citation.get("chunk_id"), citation.get("document_id"),
                         citation.get("knowledge_base_id"), citation.get("content"),
                         citation.get("page_start", 1), citation.get("page_end", 1),
                         citation.get("score", 0.0), citation.get("search_type", "vector"))
                    )

        return message_id

    async def get_session_messages(
        self,
        session_id: str,
        user_id: str = None,
        limit: int = 50
    ) -> List[ChatMessage]:
        """Get chat messages for a session with ownership check"""
        async with pool.connection() as conn:
            # If user_id provided, verify ownership
            if user_id:
                # Check if user has access to this session
                # A session is accessible if user is the creator or has access to the KB
                session_check = await conn.execute(
                    """
                    SELECT cm.user_id, cm.workspace_id
                    FROM chat_sessions cs
                    JOIN chat_messages cm ON cm.session_id = cs.id
                    WHERE cs.id = %s
                    LIMIT 1
                    """,
                    (session_id,)
                )
                session_row = await session_check.fetchone()

                if session_row:
                    # User must be the creator OR have workspace access
                    if str(session_row[0]) != user_id:
                        # Check workspace membership
                        ws_check = await conn.execute(
                            """
                            SELECT 1 FROM workspace_members
                            WHERE user_id = %s AND workspace_id = %s
                            """,
                            (user_id, session_row[1])
                        )
                        if not await ws_check.fetchone():
                            # No access - return empty
                            return []

            # Get messages
            result = await conn.execute(
                """
                SELECT id, role, content, created_at
                FROM chat_messages
                WHERE session_id = %s
                ORDER BY created_at ASC
                LIMIT %s
                """,
                (session_id, limit)
            )
            rows = await result.fetchall()

            messages = []
            for row in rows:
                # Get citations for this message
                citations_result = await conn.execute(
                    """
                    SELECT chunk_id, document_id, knowledge_base_id, content,
                           page_start, page_end, score, search_type
                    FROM citations
                    WHERE message_id = %s
                    """,
                    (row[0],)
                )
                citation_rows = await citations_result.fetchall()

                citations = [
                    Citation(
                        chunk_id=str(c[0]),
                        document_id=str(c[1]),
                        knowledge_base_id=str(c[2]),
                        content=c[3],
                        page_start=c[4],
                        page_end=c[5],
                        score=c[6],
                        search_type=c[7]
                    )
                    for c in citation_rows
                ]

                messages.append(ChatMessage(
                    id=str(row[0]),
                    role=row[1],
                    content=row[2],
                    citations=citations,
                    created_at=row[3]
                ))

            return messages

    async def format_citations_for_response(
        self,
        citations: List[Citation]
    ) -> Dict[str, Any]:
        """Format citations for API response"""
        result = []
        for c in citations:
            # Get document info
            async with pool.connection() as conn:
                doc_result = await conn.execute(
                    "SELECT filename FROM documents WHERE id = %s",
                    (c.document_id,)
                )
                doc_row = await doc_result.fetchone()
                filename = doc_row[0] if doc_row else "未知文件"

            result.append({
                "chunk_id": c.chunk_id,
                "document_id": c.document_id,
                "filename": filename,
                "content": c.content[:200] + "..." if len(c.content) > 200 else c.content,
                "page_start": c.page_start,
                "page_end": c.page_end,
                "score": round(c.score, 4),
                "search_type": c.search_type
            })

        return result


# Singleton instance
citation_service = CitationService()