"""Canonical personal-knowledge reads shared by chat, HTTP and MCP."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sage.core.database import pool
from sage.integrations.storage import cos_storage
from sage.modules.knowledge.services.audit_log_service import audit_log_service
from sage.modules.knowledge.services.hybrid_retrieval import SearchResult, hybrid_retrieval
from sage.modules.knowledge.services.principal import Principal


@dataclass(slots=True)
class DocumentInfo:
    id: str
    filename: str
    file_type: str
    mime_type: str | None
    file_size: int
    status: str
    current_revision_id: str | None
    created_at: Any
    updated_at: Any
    page_count: int | None = None
    chunk_count: int = 0
    job_status: str | None = None
    job_progress: int | None = None
    error_message: str | None = None


@dataclass(slots=True)
class DocumentChunk:
    id: str
    chunk_index: int
    content: str
    page_start: int | None
    page_end: int | None
    token_count: int | None


@dataclass(slots=True)
class DocumentChunkPage:
    document_id: str
    chunks: list[DocumentChunk]
    total: int
    page: int
    page_size: int


class ResourceNotFound(Exception):
    """Resource does not exist for the current principal."""


class KnowledgeService:
    async def search(
        self,
        query: str,
        *,
        principal: Principal,
        top_k: int = 5,
        document_id: str | None = None,
        session_id: str | None = None,
    ) -> SearchResult:
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("query must be non-empty")
        result = await hybrid_retrieval.search(
            cleaned,
            user_id=principal.user_id,
            top_k=top_k,
            document_id=document_id,
        )
        await audit_log_service.log_event(
            action="knowledge.search",
            resource_type="knowledge",
            user_id=principal.user_id,
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
            details={"top_k": top_k, "result_count": result.total},
        )
        async with pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO rag_search_logs (
                    id, user_id, agent_id, session_id, source, query,
                    vector_results, text_results, final_results,
                    retrieval_time_ms, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                """,
                (
                    uuid.uuid4(),
                    principal.user_id,
                    principal.agent_id,
                    session_id,
                    principal.source,
                    cleaned,
                    result.vector_results,
                    result.text_results,
                    result.total,
                    int(result.query_time_ms),
                ),
            )
        return result

    async def get_document(self, document_id: str, *, principal: Principal) -> DocumentInfo:
        async with pool.connection() as conn:
            row = await (await conn.execute(
                """
                SELECT d.id, d.filename, d.file_type, d.mime_type, d.file_size,
                       d.status, d.current_revision_id, d.created_at, d.updated_at,
                       r.page_count, COALESCE(r.chunk_count, 0), r.error_message,
                       j.status, j.progress
                FROM documents d
                LEFT JOIN document_revisions r ON r.id = d.current_revision_id
                LEFT JOIN LATERAL (
                    SELECT status, progress
                    FROM rag_jobs
                    WHERE document_id = d.id
                    ORDER BY created_at DESC
                    LIMIT 1
                ) j ON TRUE
                WHERE d.id = %s AND d.user_id = %s AND d.deleted_at IS NULL
                """,
                (document_id, principal.user_id),
            )).fetchone()
        if not row:
            raise ResourceNotFound("document not found")
        document = DocumentInfo(
            id=str(row[0]),
            filename=row[1],
            file_type=row[2],
            mime_type=row[3],
            file_size=int(row[4]),
            status=row[5],
            current_revision_id=str(row[6]) if row[6] else None,
            created_at=row[7],
            updated_at=row[8],
            page_count=row[9],
            chunk_count=int(row[10]),
            error_message=row[11],
            job_status=row[12],
            job_progress=row[13],
        )
        await self._audit_read(principal, document_id, "knowledge.read_document")
        return document

    async def get_document_chunks(
        self,
        document_id: str,
        *,
        principal: Principal,
        page: int = 1,
        page_size: int = 20,
    ) -> DocumentChunkPage:
        if page < 1 or not 1 <= page_size <= 200:
            raise ValueError("page must be >= 1 and page_size must be in [1, 200]")
        async with pool.connection() as conn:
            exists = await (await conn.execute(
                "SELECT 1 FROM documents WHERE id = %s AND user_id = %s AND deleted_at IS NULL",
                (document_id, principal.user_id),
            )).fetchone()
            if not exists:
                raise ResourceNotFound("document not found")
            rows = await (await conn.execute(
                """
                SELECT c.id, c.chunk_index, c.content, c.page_start, c.page_end, c.token_count
                FROM rag_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE c.document_id = %s AND c.user_id = %s
                  AND c.revision_id = d.current_revision_id
                ORDER BY c.chunk_index
                LIMIT %s OFFSET %s
                """,
                (document_id, principal.user_id, page_size, (page - 1) * page_size),
            )).fetchall()
            count_row = await (await conn.execute(
                """
                SELECT COUNT(*)
                FROM rag_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE c.document_id = %s AND c.user_id = %s
                  AND c.revision_id = d.current_revision_id
                """,
                (document_id, principal.user_id),
            )).fetchone()
        await self._audit_read(principal, document_id, "knowledge.read_chunks")
        return DocumentChunkPage(
            document_id=document_id,
            chunks=[
                DocumentChunk(
                    id=str(row[0]),
                    chunk_index=int(row[1]),
                    content=row[2],
                    page_start=row[3],
                    page_end=row[4],
                    token_count=row[5],
                )
                for row in rows
            ],
            total=int(count_row[0]) if count_row else 0,
            page=page,
            page_size=page_size,
        )

    async def get_download_url(self, document_id: str, *, principal: Principal) -> str:
        async with pool.connection() as conn:
            row = await (await conn.execute(
                """
                SELECT storage_key
                FROM documents
                WHERE id = %s AND user_id = %s AND deleted_at IS NULL
                """,
                (document_id, principal.user_id),
            )).fetchone()
        if not row or not row[0]:
            raise ResourceNotFound("document not found")
        url = await cos_storage.create_presigned_download_url(row[0])
        await self._audit_read(principal, document_id, "knowledge.download_url")
        return url

    @staticmethod
    async def _audit_read(principal: Principal, resource_id: str, action: str) -> None:
        await audit_log_service.log_event(
            action=action,
            resource_type="document",
            resource_id=resource_id,
            user_id=principal.user_id,
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )


knowledge_service = KnowledgeService()
