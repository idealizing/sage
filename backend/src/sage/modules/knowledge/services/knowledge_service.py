"""Canonical KnowledgeService — single source of truth for knowledge reads.

Consolidates the RAG search, document lookup, chunk listing, download-URL
issuance, and KB listing operations that were previously scattered across
``search_api``, ``documents_api``, ``statistics_api``, ``knowledge_bases_api``
and the chat agent's ``create_rag_tool`` closure.

Every method:
  1. Resolves the caller's effective permissions via
     :class:`PermissionService` (which dispatches on ``principal.type``).
  2. Writes a structured ``audit_events`` row carrying
     ``agent_id`` / ``principal_type`` / ``source`` so chat, web, and MCP
     calls are uniformly auditable.
  3. For ``search()``, also writes a ``rag_search_logs`` row carrying the
     same provenance columns.

Service-level types are dataclasses — transport-agnostic. The HTTP layer
keeps its Pydantic response models; the MCP layer converts to dicts.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from sage.core.database import pool
from sage.modules.knowledge.services.audit_log_service import audit_log_service
from sage.modules.knowledge.services.hybrid_retrieval import (
    SearchResult,
    hybrid_retrieval,
)
from sage.modules.knowledge.services.permission_service import permission_service
from sage.modules.knowledge.services.principal import Principal
from sage.integrations.storage import cos_storage


# =============================================================================
# Service-level types
# =============================================================================

@dataclass
class DocumentInfo:
    id: str
    knowledge_base_id: str
    filename: str
    file_type: str
    status: str
    current_revision_id: Optional[str]
    created_at: Any
    job_status: Optional[str] = None
    job_progress: Optional[int] = None
    error_message: Optional[str] = None


@dataclass
class DocumentChunk:
    id: str
    chunk_index: int
    content: str
    page_start: Optional[int]
    page_end: Optional[int]
    token_count: Optional[int]


@dataclass
class DocumentChunkPage:
    document_id: str
    chunks: List[DocumentChunk]
    total: int
    page: int
    page_size: int


@dataclass
class KnowledgeBaseInfo:
    id: str
    name: str
    description: Optional[str]
    status: str
    role: str
    created_at: Any
    updated_at: Optional[Any] = None
    document_count: Optional[int] = None
    ready_document_count: Optional[int] = None
    processing_document_count: Optional[int] = None
    failed_document_count: Optional[int] = None
    chunk_count: Optional[int] = None
    total_size_bytes: Optional[int] = None
    agent_count: Optional[int] = None


# =============================================================================
# PermissionError — raised by the service layer when access is denied.
# Transport layer (HTTP / MCP) translates to its own error code.
# =============================================================================

class PermissionDenied(Exception):
    """Raised when a Principal is not allowed to access the requested resource."""


class ResourceNotFound(Exception):
    """Raised when a document / KB / chunk is missing."""


# =============================================================================
# KnowledgeService
# =============================================================================

class KnowledgeService:
    """Canonical knowledge reads. Used by chat, web, and MCP."""

    def __init__(self) -> None:
        self._perms = permission_service
        self._retrieval = hybrid_retrieval
        self._audit = audit_log_service

    # ---------------- search ----------------

    async def search(
        self,
        query: str,
        *,
        principal: Principal,
        workspace_id: str,
        knowledge_base_ids: Optional[List[str]] = None,
        top_k: int = 5,
        search_types: Optional[List[str]] = None,
    ) -> SearchResult:
        """Permission-bounded hybrid search.

        Steps:
          1. Resolve the effective KB list (principal's scope ∩ ``requested``).
          2. Call :class:`HybridRetrievalService.search`.
          3. Log to ``audit_events`` AND ``rag_search_logs``.

        Returns the raw :class:`SearchResult`. Empty result with no error is
        a valid "no matches" response — caller decides how to phrase it.
        """
        if not query or not query.strip():
            raise ValueError("query must be non-empty")

        effective_kb_ids = await self._perms.resolve_kb_scope(
            principal, workspace_id, knowledge_base_ids
        )

        start = time.time()
        result = await self._retrieval.search(
            query=query,
            knowledge_base_ids=effective_kb_ids,
            top_k=top_k,
            search_types=search_types,
        )
        elapsed_ms = int((time.time() - start) * 1000)

        # Audit + retrieval log. Use the (possibly empty) effective list as
        # workspace_id we log; some flows (search_api.py) don't pass a workspace.
        await self._audit.log_event(
            action="knowledge.search",
            resource_type="knowledge",
            user_id=principal.user_id,
            workspace_id=workspace_id,
            details={
                "query_length": len(query),
                "kb_count_requested": len(knowledge_base_ids) if knowledge_base_ids else 0,
                "kb_count_effective": len(effective_kb_ids),
                "top_k": top_k,
                "result_count": result.total,
                "query_time_ms": elapsed_ms,
            },
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )

        await self._log_search(
            principal=principal,
            workspace_id=workspace_id,
            kb_ids=effective_kb_ids,
            query=query,
            result=result,
            elapsed_ms=elapsed_ms,
        )

        return result

    # ---------------- get_document ----------------

    async def get_document(
        self, document_id: str, *, principal: Principal
    ) -> DocumentInfo:
        doc = await self._fetch_document(document_id)
        if not doc:
            raise ResourceNotFound(f"document {document_id} not found")
        if not await self._perms.can_read_document(principal, document_id):
            raise PermissionDenied(f"no access to document {document_id}")

        await self._audit.log_event(
            action="knowledge.read_document",
            resource_type="document",
            user_id=principal.user_id,
            workspace_id=None,
            knowledge_base_id=doc.knowledge_base_id,
            resource_id=document_id,
            details={"filename": doc.filename, "status": doc.status},
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )
        return doc

    # ---------------- get_document_chunks ----------------

    async def get_document_chunks(
        self,
        document_id: str,
        *,
        principal: Principal,
        page: int = 1,
        page_size: int = 20,
    ) -> DocumentChunkPage:
        if page < 1 or page_size < 1 or page_size > 200:
            raise ValueError("page must be >= 1, page_size in [1, 200]")
        if not await self._perms.can_read_document(principal, document_id):
            raise PermissionDenied(f"no access to document {document_id}")

        async with pool.connection() as conn:
            rows = await (await conn.execute(
                """
                SELECT id, chunk_index, content, page_start, page_end, token_count
                FROM rag_chunks_new
                WHERE document_id = %s
                ORDER BY chunk_index
                LIMIT %s OFFSET %s
                """,
                (document_id, page_size, (page - 1) * page_size),
            )).fetchall()
            total = await (await conn.execute(
                "SELECT COUNT(*) FROM rag_chunks_new WHERE document_id = %s",
                (document_id,),
            )).fetchone()

        await self._audit.log_event(
            action="knowledge.read_chunks",
            resource_type="document",
            user_id=principal.user_id,
            resource_id=document_id,
            details={"page": page, "page_size": page_size, "returned": len(rows)},
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )
        return DocumentChunkPage(
            document_id=document_id,
            chunks=[
                DocumentChunk(
                    id=str(r[0]),
                    chunk_index=r[1],
                    content=r[2],
                    page_start=r[3],
                    page_end=r[4],
                    token_count=r[5],
                )
                for r in rows
            ],
            total=total[0] if total else 0,
            page=page,
            page_size=page_size,
        )

    # ---------------- get_download_url ----------------

    async def get_download_url(
        self, document_id: str, *, principal: Principal
    ) -> str:
        if not await self._perms.can_read_document(principal, document_id):
            raise PermissionDenied(f"no access to document {document_id}")

        async with pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT storage_key, knowledge_base_id, filename FROM documents "
                "WHERE id = %s AND deleted_at IS NULL",
                (document_id,),
            )).fetchone()
        if not row or not row[0]:
            raise ResourceNotFound(f"document {document_id} not found")

        url = await cos_storage.create_presigned_download_url(row[0])

        await self._audit.log_event(
            action="knowledge.download_url",
            resource_type="document",
            user_id=principal.user_id,
            knowledge_base_id=str(row[1]),
            resource_id=document_id,
            details={"filename": row[2]},
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )
        return url

    # ---------------- list_knowledge_bases ----------------

    async def list_knowledge_bases(
        self, workspace_id: str, *, principal: Principal
    ) -> List[KnowledgeBaseInfo]:
        # For user principals we want full metadata; for agents, only the
        # subset in agents.allowed_kb_ids. In both cases, return the joined
        # metadata for visibility AND the same aggregation fields the HTTP
        # ``list_knowledge_bases`` returns (so MCP clients see parity).

        if principal.is_user:
            rows = await self._perms.get_user_allowed_knowledge_bases(
                principal.user_id, workspace_id
            )
            infos = [
                KnowledgeBaseInfo(
                    id=str(r["id"]),
                    name=r["name"],
                    description=r.get("description"),
                    status=r["status"],
                    role=r["role"],
                    created_at=r["created_at"],
                    updated_at=r.get("updated_at"),
                )
                for r in rows
            ]
        else:
            # Agent: intersect allowed_kb_ids with active KBs in workspace
            accessible = await self._perms.list_accessible_kb_ids(principal, workspace_id)
            if not accessible:
                return []
            async with pool.connection() as conn:
                rows = await (await conn.execute(
                    """
                    SELECT id, name, description, status, created_at, updated_at
                    FROM knowledge_bases
                    WHERE workspace_id = %s AND status = 'active' AND id = ANY(%s::uuid[])
                    ORDER BY created_at DESC
                    """,
                    (workspace_id, accessible),
                )).fetchall()
            infos = [
                KnowledgeBaseInfo(
                    id=str(r[0]),
                    name=r[1],
                    description=r[2],
                    status=r[3],
                    role="agent",  # agents don't have a per-KB role, but we tag it for the UI
                    created_at=r[4],
                    updated_at=r[5],
                )
                for r in rows
            ]

        if not infos:
            return infos

        await self._enrich_kbs_with_stats(infos)
        return infos

    async def _enrich_kbs_with_stats(self, infos: List[KnowledgeBaseInfo]) -> None:
        """Fill aggregation fields on each ``KnowledgeBaseInfo`` in-place.

        Pulled out of ``list_knowledge_bases`` so unit tests can patch it
        and avoid hitting the DB. The HTTP list endpoint duplicates this
        logic directly (it can't easily share the helper because it needs
        the response on a single connection to keep the snapshot consistent).
        """
        kb_ids = [k.id for k in infos]
        async with pool.connection() as conn:
            doc_rows = await (await conn.execute(
                """
                SELECT knowledge_base_id,
                       COUNT(*),
                       COUNT(*) FILTER (WHERE status = 'ready'),
                       COUNT(*) FILTER (WHERE status IN ('parsing','chunking','embedding')),
                       COUNT(*) FILTER (WHERE status = 'failed'),
                       COALESCE(SUM(file_size), 0)
                FROM documents
                WHERE knowledge_base_id = ANY(%s::uuid[]) AND deleted_at IS NULL
                GROUP BY knowledge_base_id
                """,
                (kb_ids,),
            )).fetchall()
            doc_stats = {str(r[0]): r for r in doc_rows}

            chunk_rows = await (await conn.execute(
                "SELECT knowledge_base_id, COUNT(*) FROM rag_chunks_new "
                "WHERE knowledge_base_id = ANY(%s::uuid[]) "
                "GROUP BY knowledge_base_id",
                (kb_ids,),
            )).fetchall()
            chunk_count = {str(r[0]): int(r[1]) for r in chunk_rows}

            agent_rows = await (await conn.execute(
                """
                SELECT kb.id, COUNT(DISTINCT a.id)
                FROM knowledge_bases kb
                LEFT JOIN agents a
                  ON a.workspace_id = kb.workspace_id
                  AND a.status = 'active'
                  AND (a.allowed_kb_ids IS NULL OR kb.id = ANY(a.allowed_kb_ids))
                WHERE kb.id = ANY(%s::uuid[])
                GROUP BY kb.id
                """,
                (kb_ids,),
            )).fetchall()
            agent_count = {str(r[0]): int(r[1]) for r in agent_rows}

        for info in infos:
            ds = doc_stats.get(info.id)
            if ds:
                info.document_count = int(ds[1] or 0)
                info.ready_document_count = int(ds[2] or 0)
                info.processing_document_count = int(ds[3] or 0)
                info.failed_document_count = int(ds[4] or 0)
                info.total_size_bytes = int(ds[5] or 0)
            else:
                info.document_count = 0
                info.ready_document_count = 0
                info.processing_document_count = 0
                info.failed_document_count = 0
                info.total_size_bytes = 0
            info.chunk_count = chunk_count.get(info.id, 0)
            info.agent_count = agent_count.get(info.id, 0)

    # ---------------- helpers ----------------

    async def _fetch_document(self, document_id: str) -> Optional[DocumentInfo]:
        async with pool.connection() as conn:
            row = await (await conn.execute(
                """
                SELECT d.id, d.knowledge_base_id, d.filename, d.file_type,
                       d.status, d.current_revision_id, d.created_at,
                       r.error_message,
                       j.status as job_status, j.progress
                FROM documents d
                LEFT JOIN document_revisions r ON r.id = d.current_revision_id
                LEFT JOIN rag_jobs j ON j.document_id = d.id AND j.status IN ('pending','running')
                WHERE d.id = %s AND d.deleted_at IS NULL
                """,
                (document_id,),
            )).fetchone()
        if not row:
            return None
        return DocumentInfo(
            id=str(row[0]),
            knowledge_base_id=str(row[1]),
            filename=row[2],
            file_type=row[3],
            status=row[4],
            current_revision_id=str(row[5]) if row[5] else None,
            created_at=row[6],
            error_message=row[7],
            job_status=row[8] if row[8] else None,
            job_progress=row[9] if row[9] else None,
        )

    async def _log_search(
        self,
        *,
        principal: Principal,
        workspace_id: str,
        kb_ids: List[str],
        query: str,
        result: SearchResult,
        elapsed_ms: int,
    ) -> None:
        log_id = str(uuid.uuid4())
        # Per-call rag_search_logs row. We split vector / fulltext counts
        # out of result.search_types (which is just the requested types).
        # We don't have a clean per-type count from SearchResult, so we
        # log total + latency and let the audit_events row carry the rest.
        async with pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO rag_search_logs (
                    id, user_id, workspace_id, query, knowledge_base_ids,
                    final_results, retrieval_time_ms, is_agent_triggered,
                    agent_id, source, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                """,
                (
                    log_id,
                    principal.user_id,
                    workspace_id,
                    query,
                    kb_ids,
                    result.total,
                    elapsed_ms,
                    principal.is_agent,  # is_agent_triggered
                    principal.agent_id,
                    principal.source,
                ),
            )


# Module-level singleton
knowledge_service = KnowledgeService()
