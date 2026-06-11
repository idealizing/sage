"""Statistics API for knowledge base management"""
from typing import Dict, Any, List
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from sage.modules.auth import get_current_user
from sage.core.database import pool
from sage.modules.knowledge.services.permission_service import permission_service


router = APIRouter(prefix="/statistics", tags=["statistics"])


class KnowledgeBaseStats(BaseModel):
    """Knowledge base statistics"""
    knowledge_base_id: str
    total_documents: int
    ready_documents: int
    processing_documents: int
    failed_documents: int
    total_chunks: int
    total_size_bytes: int


class WorkspaceStats(BaseModel):
    """Workspace statistics"""
    workspace_id: str
    total_knowledge_bases: int
    total_documents: int
    total_chunks: int
    total_size_bytes: int


@router.get("/workspaces/{workspace_id}", response_model=WorkspaceStats)
async def get_workspace_stats(
    workspace_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get workspace statistics"""
    user_id = current_user["id"]

    # Check workspace access
    if not await permission_service.can_access_workspace(user_id, workspace_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this workspace"
        )

    async with pool.connection() as conn:
        # Get KB stats
        kb_result = await conn.execute(
            """
            SELECT COUNT(*) as total_kb
            FROM knowledge_bases
            WHERE workspace_id = %s AND status = 'active'
            """,
            (workspace_id,)
        )
        kb_row = await kb_result.fetchone()

        # Get document stats
        doc_result = await conn.execute(
            """
            SELECT
                COUNT(DISTINCT d.id) as total_docs,
                COALESCE(SUM(d.file_size), 0) as total_size
            FROM documents d
            JOIN knowledge_bases kb ON kb.id = d.knowledge_base_id
            WHERE kb.workspace_id = %s AND d.status != 'deleted'
            """,
            (workspace_id,)
        )
        doc_row = await doc_result.fetchone()

        # Get chunk stats
        chunk_result = await conn.execute(
            """
            SELECT COUNT(*)
            FROM rag_chunks_new rc
            JOIN knowledge_bases kb ON kb.id = rc.knowledge_base_id
            WHERE kb.workspace_id = %s
            """,
            (workspace_id,)
        )
        chunk_row = await chunk_result.fetchone()

    return WorkspaceStats(
        workspace_id=workspace_id,
        total_knowledge_bases=kb_row[0] if kb_row else 0,
        total_documents=doc_row[0] if doc_row else 0,
        total_chunks=chunk_row[0] if chunk_row else 0,
        total_size_bytes=doc_row[1] if doc_row else 0
    )


@router.get("/knowledge-bases/{knowledge_base_id}", response_model=KnowledgeBaseStats)
async def get_knowledge_base_stats(
    knowledge_base_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get knowledge base statistics"""
    user_id = current_user["id"]

    # Check KB access
    if not await permission_service.can_access_knowledge_base(user_id, knowledge_base_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this knowledge base"
        )

    async with pool.connection() as conn:
        # Get document stats by status
        doc_result = await conn.execute(
            """
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN status = 'ready' THEN 1 ELSE 0 END) as ready,
                SUM(CASE WHEN status IN ('parsing', 'chunking', 'embedding') THEN 1 ELSE 0 END) as processing,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed,
                COALESCE(SUM(file_size), 0) as total_size
            FROM documents
            WHERE knowledge_base_id = %s AND status != 'deleted'
            """,
            (knowledge_base_id,)
        )
        doc_row = await doc_result.fetchone()

        # Get chunk count
        chunk_result = await conn.execute(
            "SELECT COUNT(*) FROM rag_chunks_new WHERE knowledge_base_id = %s",
            (knowledge_base_id,)
        )
        chunk_row = await chunk_result.fetchone()

    return KnowledgeBaseStats(
        knowledge_base_id=knowledge_base_id,
        total_documents=doc_row[0] if doc_row else 0,
        ready_documents=doc_row[1] if doc_row else 0,
        processing_documents=doc_row[2] if doc_row else 0,
        failed_documents=doc_row[3] if doc_row else 0,
        total_chunks=chunk_row[0] if chunk_row else 0,
        total_size_bytes=doc_row[4] if doc_row else 0
    )


@router.get("/documents/{document_id}/chunks")
async def get_document_chunks(
    document_id: str,
    page: int = 1,
    page_size: int = 20,
    current_user: dict = Depends(get_current_user)
):
    """Get document chunks with pagination"""
    user_id = current_user["id"]

    # Get document to find KB
    async with pool.connection() as conn:
        doc_result = await conn.execute(
            "SELECT knowledge_base_id FROM documents WHERE id = %s",
            (document_id,)
        )
        doc_row = await doc_result.fetchone()

        if not doc_row:
            raise HTTPException(status_code=404, detail="Document not found")

        kb_id = doc_row[0]

    # Check KB access
    if not await permission_service.can_access_knowledge_base(user_id, kb_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this knowledge base"
        )

    # Get chunks
    async with pool.connection() as conn:
        offset = (page - 1) * page_size

        chunks_result = await conn.execute(
            """
            SELECT id, chunk_index, content, page_start, page_end, token_count
            FROM rag_chunks_new
            WHERE document_id = %s
            ORDER BY chunk_index
            LIMIT %s OFFSET %s
            """,
            (document_id, page_size, offset)
        )
        chunk_rows = await chunks_result.fetchall()

        total_result = await conn.execute(
            "SELECT COUNT(*) FROM rag_chunks_new WHERE document_id = %s",
            (document_id,)
        )
        total_row = await total_result.fetchone()

    return {
        "document_id": document_id,
        "chunks": [
            {
                "id": str(row[0]),
                "chunk_index": row[1],
                "content": row[2],
                "page_start": row[3],
                "page_end": row[4],
                "token_count": row[5]
            }
            for row in chunk_rows
        ],
        "total": total_row[0] if total_row else 0,
        "page": page,
        "page_size": page_size
    }