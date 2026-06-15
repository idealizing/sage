"""Document upload and management API"""
import hashlib
import logging
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Query
from pydantic import BaseModel, Field
from datetime import datetime

from sage.modules.auth import get_current_user
from sage.core.database import pool
from sage.integrations.storage.cos import cos_storage
from sage.modules.knowledge.services.audit_log_service import audit_log_service
from sage.modules.knowledge.services.permission_service import permission_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])


async def _get_doc_with_kb_role(
    document_id: str, user_id: str
) -> tuple[str, Optional[str], dict]:
    """Resolve a document's KB and the user's role on that KB.

    Centralises the lookup so single-document endpoints can't accidentally
    pass ``document_id`` where ``knowledge_base_id`` is required — the bug
    that previously made DELETE/reindex/download return 403 for everyone.

    Returns ``(kb_id, role, extra)`` where ``extra`` carries fields useful
    for audit logging and downstream work (``filename``, ``storage_key``,
    ``workspace_id``). Raises 404 if the document is missing or
    soft-deleted.
    """
    async with pool.connection() as conn:
        row = await (await conn.execute(
            """
            SELECT d.knowledge_base_id, d.filename, d.storage_key, kb.workspace_id
            FROM documents d
            JOIN knowledge_bases kb ON kb.id = d.knowledge_base_id
            WHERE d.id = %s AND d.deleted_at IS NULL
            """,
            (document_id,),
        )).fetchone()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    kb_id = str(row[0])
    role = await permission_service.get_user_knowledge_base_role(user_id, kb_id)
    return kb_id, role, {
        "filename": row[1],
        "storage_key": row[2],
        "workspace_id": str(row[3]),
    }


class DocumentResponse(BaseModel):
    """Document response"""
    id: str
    knowledge_base_id: str
    filename: str
    file_type: str
    mime_type: Optional[str]
    file_size: Optional[int]
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class DocumentListItem(DocumentResponse):
    """Document list row — adds revision/job fields so the management table
    can render status, progress, and errors without a second fetch."""
    current_revision_id: Optional[str] = None
    job_status: Optional[str] = None
    job_progress: Optional[int] = None
    error_message: Optional[str] = None


class DocumentListResponse(BaseModel):
    """Paginated document list envelope."""
    items: List[DocumentListItem]
    total: int
    page: int
    page_size: int


class DocumentStatusResponse(BaseModel):
    """Document with job status"""
    id: str
    knowledge_base_id: str
    filename: str
    file_type: str
    status: str
    current_revision_id: Optional[str]
    created_at: datetime
    job_status: Optional[str] = None
    job_progress: Optional[int] = None
    error_message: Optional[str] = None


class DocumentStatusSummaryItem(BaseModel):
    """Compact polling payload returned by ``GET .../status-summary``."""
    id: str
    status: str
    current_revision_id: Optional[str] = None
    job_status: Optional[str] = None
    job_progress: Optional[int] = None
    error_message: Optional[str] = None


class BatchIdsRequest(BaseModel):
    document_ids: List[str] = Field(..., min_length=1, max_length=500)


class UploadResponse(BaseModel):
    """Upload response"""
    document_id: str
    job_id: str
    status: str


class ReindexResponse(BaseModel):
    """Reindex response"""
    document_id: str
    job_id: str


# Allowed file extensions
ALLOWED_EXTENSIONS = {
    "pdf", "docx", "doc", "pptx", "ppt",
    "md", "txt", "html", "htm",
    "csv", "xlsx", "xls", "json"
}

# File size limit: 50MB
MAX_FILE_SIZE = 50 * 1024 * 1024


def get_file_type(filename: str) -> str:
    """Get file type from filename"""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return ext if ext in ALLOWED_EXTENSIONS else "unknown"


@router.post("/knowledge-bases/{knowledge_base_id}/documents", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    knowledge_base_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    """Upload a document to knowledge base"""
    # Check permission (owner or editor)
    if not await permission_service.can_edit_knowledge_base(current_user["id"], knowledge_base_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No permission to upload to this knowledge base"
        )

    # Validate file
    filename = file.filename or "unknown"
    file_type = get_file_type(filename)

    if file_type == "unknown":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type not supported. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"
        )

    # Read file content
    content = await file.read()
    file_size = len(content)

    if file_size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large. Maximum size: {MAX_FILE_SIZE // (1024*1024)}MB"
        )

    if file_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty file"
        )

    # Compute SHA-256
    sha256 = hashlib.sha256(content).hexdigest()
    user_id = current_user["id"]

    # Get workspace_id for storage path
    async with pool.connection() as conn:
        result = await conn.execute(
            "SELECT workspace_id FROM knowledge_bases WHERE id = %s",
            (knowledge_base_id,)
        )
        row = await result.fetchone()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found"
            )
        workspace_id = str(row[0])

        # Check for duplicate (same sha256 in same kb)
        result = await conn.execute(
            """
            SELECT id FROM documents
            WHERE knowledge_base_id = %s AND sha256 = %s AND deleted_at IS NULL
            """,
            (knowledge_base_id, sha256)
        )
        existing = await result.fetchone()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Document with same content already exists"
            )

        # Create document record
        # Note: storage_key will be updated after successful COS upload
        document_id = uuid.uuid4()
        document = await conn.execute(
            """
            INSERT INTO documents (
                id, knowledge_base_id, filename, file_type, mime_type,
                file_size, sha256, storage_provider, storage_key, status, created_by,
                created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, '', 'uploading', %s, NOW(), NOW())
            RETURNING id, knowledge_base_id, filename, file_type, mime_type, file_size, status, created_at
            """,
            (document_id, knowledge_base_id, filename, file_type, file.content_type,
             file_size, sha256, "cos", user_id)
        )
        doc_row = await document.fetchone()

        # Create first revision
        revision_id = uuid.uuid4()
        await conn.execute(
            """
            INSERT INTO document_revisions (
                id, document_id, revision_number, status, created_at
            ) VALUES (%s, %s, 1, 'pending', NOW())
            """,
            (revision_id, document_id)
        )

        # Update document with current revision
        await conn.execute(
            """
            UPDATE documents SET current_revision_id = %s WHERE id = %s
            """,
            (revision_id, document_id)
        )

        # Create ingest job
        job_id = uuid.uuid4()
        await conn.execute(
            """
            INSERT INTO rag_jobs (
                id, job_type, document_id, revision_id, status, priority,
                attempt_count, max_attempts, available_at, created_at
            ) VALUES (%s, 'ingest', %s, %s, 'pending', 0, 0, 3, NOW(), NOW())
            """,
            (job_id, document_id, revision_id)
        )

        # Upload file to COS
        try:
            storage_key = await cos_storage.upload_bytes(
                content,
                workspace_id,
                knowledge_base_id,
                str(document_id),
                sha256,
                filename,
                file.content_type
            )

            # Update document with storage key
            await conn.execute(
                "UPDATE documents SET storage_key = %s WHERE id = %s",
                (storage_key, document_id)
            )

        except Exception as e:
            logger.exception("Document upload failed: %s", e)
            # Mark document as failed
            await conn.execute(
                "UPDATE documents SET status = 'failed' WHERE id = %s",
                (document_id,)
            )
            await conn.execute(
                "UPDATE document_revisions SET status = 'failed', error_message = %s WHERE id = %s",
                (str(e), revision_id)
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to upload to storage: {str(e)}"
            )

    # Audit AFTER the COS upload commits — a failure above raises before we
    # get here, so audit_events only records successful uploads.
    await audit_log_service.log_event(
        action="document.upload",
        resource_type="document",
        user_id=user_id,
        workspace_id=workspace_id,
        knowledge_base_id=knowledge_base_id,
        resource_id=str(document_id),
        details={
            "filename": filename,
            "file_size": file_size,
            "file_type": file_type,
            "sha256": sha256,
            "job_id": str(job_id),
        },
        principal_type="user",
        source="web",
    )

    return UploadResponse(
        document_id=str(document_id),
        job_id=str(job_id),
        status="queued"
    )


@router.get("/knowledge-bases/{knowledge_base_id}/documents", response_model=DocumentListResponse)
async def list_documents(
    knowledge_base_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    q: Optional[str] = Query(None, description="Case-insensitive filename substring"),
    status_filter: Optional[str] = Query(
        None,
        alias="status",
        description="Filter by document status",
    ),
    current_user: dict = Depends(get_current_user)
):
    """List documents in a knowledge base with pagination, search, and status filter.

    The status filter query parameter is exposed as ``?status=`` to the
    client; we bind it to ``status_filter`` internally so it doesn't
    shadow the imported ``fastapi.status`` module (which is used right
    below to raise 403). Pre-fix this shadowing caused any forbidden
    caller to get a 500 ``AttributeError`` instead of 403.
    """
    if not await permission_service.can_access_knowledge_base(current_user["id"], knowledge_base_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this knowledge base"
        )

    where_clauses = ["d.knowledge_base_id = %s", "d.deleted_at IS NULL"]
    params: list = [knowledge_base_id]
    if q:
        where_clauses.append("d.filename ILIKE %s")
        params.append(f"%{q}%")
    if status_filter:
        where_clauses.append("d.status = %s")
        params.append(status_filter)
    where_sql = " AND ".join(where_clauses)

    offset = (page - 1) * page_size

    async with pool.connection() as conn:
        count_row = await (await conn.execute(
            f"SELECT COUNT(*) FROM documents d WHERE {where_sql}",
            params,
        )).fetchone()
        total = int(count_row[0] if count_row else 0)

        rows = await (await conn.execute(
            f"""
            SELECT d.id, d.knowledge_base_id, d.filename, d.file_type, d.mime_type,
                   d.file_size, d.status, d.created_at,
                   d.current_revision_id,
                   r.error_message,
                   j.status AS job_status, j.progress
            FROM documents d
            LEFT JOIN document_revisions r ON r.id = d.current_revision_id
            LEFT JOIN LATERAL (
                SELECT status, progress
                FROM rag_jobs
                WHERE document_id = d.id AND status IN ('pending', 'running')
                ORDER BY created_at DESC
                LIMIT 1
            ) j ON true
            WHERE {where_sql}
            ORDER BY d.created_at DESC
            LIMIT %s OFFSET %s
            """,
            params + [page_size, offset],
        )).fetchall()

    items = [
        DocumentListItem(
            id=str(r[0]),
            knowledge_base_id=str(r[1]),
            filename=r[2],
            file_type=r[3],
            mime_type=r[4],
            file_size=r[5],
            status=r[6],
            created_at=r[7],
            current_revision_id=str(r[8]) if r[8] else None,
            error_message=r[9],
            job_status=r[10] if r[10] else None,
            job_progress=int(r[11]) if r[11] is not None else None,
        )
        for r in rows
    ]
    return DocumentListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/knowledge-bases/{knowledge_base_id}/documents/status-summary", response_model=List[DocumentStatusSummaryItem])
async def get_documents_status_summary(
    knowledge_base_id: str,
    ids: Optional[str] = Query(None, description="Comma-separated document ids; omit for all pending docs in the KB"),
    current_user: dict = Depends(get_current_user)
):
    """Polling-friendly compact status payload.

    Frontend's status poller previously called the full document list every
    3s; with pagination that breaks (only page 1 is checked). This endpoint
    returns just the status fields for a small id set, with permission and
    soft-delete filters applied. Used by ``startStatusPolling`` in the
    frontend store.
    """
    if not await permission_service.can_access_knowledge_base(current_user["id"], knowledge_base_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this knowledge base"
        )

    requested_ids: Optional[List[str]] = None
    if ids:
        requested_ids = [s for s in ids.split(",") if s]
        if not requested_ids:
            requested_ids = None

    async with pool.connection() as conn:
        if requested_ids is not None:
            rows = await (await conn.execute(
                """
                SELECT d.id, d.status, d.current_revision_id,
                       r.error_message,
                       j.status AS job_status, j.progress
                FROM documents d
                LEFT JOIN document_revisions r ON r.id = d.current_revision_id
                LEFT JOIN LATERAL (
                    SELECT status, progress
                    FROM rag_jobs
                    WHERE document_id = d.id AND status IN ('pending', 'running')
                    ORDER BY created_at DESC
                    LIMIT 1
                ) j ON true
                WHERE d.knowledge_base_id = %s
                  AND d.deleted_at IS NULL
                  AND d.id = ANY(%s::uuid[])
                """,
                (knowledge_base_id, requested_ids),
            )).fetchall()
        else:
            rows = await (await conn.execute(
                """
                SELECT d.id, d.status, d.current_revision_id,
                       r.error_message,
                       j.status AS job_status, j.progress
                FROM documents d
                LEFT JOIN document_revisions r ON r.id = d.current_revision_id
                LEFT JOIN LATERAL (
                    SELECT status, progress
                    FROM rag_jobs
                    WHERE document_id = d.id AND status IN ('pending', 'running')
                    ORDER BY created_at DESC
                    LIMIT 1
                ) j ON true
                WHERE d.knowledge_base_id = %s
                  AND d.deleted_at IS NULL
                  AND d.status NOT IN ('ready', 'failed', 'deleted')
                """,
                (knowledge_base_id,),
            )).fetchall()

    return [
        DocumentStatusSummaryItem(
            id=str(r[0]),
            status=r[1],
            current_revision_id=str(r[2]) if r[2] else None,
            error_message=r[3],
            job_status=r[4] if r[4] else None,
            job_progress=int(r[5]) if r[5] is not None else None,
        )
        for r in rows
    ]


@router.get("/{document_id}", response_model=DocumentStatusResponse)
async def get_document(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get document status"""
    # Resolve doc, KB id, and the caller's role on that KB. The helper raises
    # 404 when the doc is missing or soft-deleted.
    _kb_id, role, _ = await _get_doc_with_kb_role(document_id, current_user["id"])
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this document"
        )

    async with pool.connection() as conn:
        # LATERAL subquery picks the most recent active job per document.
        # The previous LEFT JOIN produced duplicate rows when a doc had
        # both a stale and a fresh active job (e.g. user re-triggered
        # reindex while one was still running).
        result = await conn.execute(
            """
            SELECT d.id, d.knowledge_base_id, d.filename, d.file_type,
                   d.status, d.current_revision_id, d.created_at,
                   r.status as revision_status, r.error_message,
                   j.status as job_status, j.progress
            FROM documents d
            LEFT JOIN document_revisions r ON r.id = d.current_revision_id
            LEFT JOIN LATERAL (
                SELECT status, progress
                FROM rag_jobs
                WHERE document_id = d.id AND status IN ('pending', 'running')
                ORDER BY created_at DESC
                LIMIT 1
            ) j ON true
            WHERE d.id = %s AND d.deleted_at IS NULL
            """,
            (document_id,)
        )
        row = await result.fetchone()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )

    return DocumentStatusResponse(
        id=str(row[0]),
        knowledge_base_id=str(row[1]),
        filename=row[2],
        file_type=row[3],
        status=row[4],
        current_revision_id=str(row[5]) if row[5] else None,
        created_at=row[6],
        job_status=row[9] if row[9] else None,
        job_progress=row[10] if row[10] else None,
        error_message=row[8]
    )


@router.delete("/{document_id}")
async def delete_document(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Delete a document"""
    user_id = current_user["id"]
    # Permission check via the centralised helper. Pre-fix this endpoint
    # passed ``document_id`` to ``get_user_knowledge_base_role`` where a
    # ``knowledge_base_id`` was expected, so role lookup always returned
    # None and every caller hit 403.
    kb_id, role, extra = await _get_doc_with_kb_role(document_id, user_id)
    if role not in ("owner", "editor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No permission to delete this document"
        )

    async with pool.connection() as conn:
        # Soft delete
        await conn.execute(
            "UPDATE documents SET deleted_at = NOW(), status = 'deleted' WHERE id = %s",
            (document_id,)
        )

        # Create delete job — the worker handles COS cleanup so the
        # HTTP path doesn't block on network I/O.
        job_id = uuid.uuid4()
        await conn.execute(
            """
            INSERT INTO rag_jobs (id, job_type, document_id, status, created_at)
            VALUES (%s, 'delete', %s, 'pending', NOW())
            """,
            (job_id, document_id)
        )

    await audit_log_service.log_event(
        action="document.delete",
        resource_type="document",
        user_id=user_id,
        workspace_id=extra["workspace_id"],
        knowledge_base_id=kb_id,
        resource_id=document_id,
        details={"filename": extra["filename"], "job_id": str(job_id)},
        principal_type="user",
        source="web",
    )

    return {"message": "Document deletion queued", "job_id": str(job_id)}


@router.post("/{document_id}/reindex", response_model=ReindexResponse)
async def reindex_document(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Reindex a document"""
    user_id = current_user["id"]
    # Same pre-fix bug as DELETE — pass kb_id, not document_id, to the
    # role check. The helper takes care of it now.
    kb_id, role, extra = await _get_doc_with_kb_role(document_id, user_id)
    if role not in ("owner", "editor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No permission to reindex this document"
        )

    async with pool.connection() as conn:
        # Create new revision
        revision_id = uuid.uuid4()
        await conn.execute(
            """
            INSERT INTO document_revisions (id, document_id, revision_number, status, created_at)
            SELECT %s, %s, COALESCE(MAX(revision_number), 0) + 1, 'pending', NOW()
            FROM document_revisions WHERE document_id = %s
            """,
            (revision_id, document_id, document_id)
        )

        # Update document
        await conn.execute(
            "UPDATE documents SET current_revision_id = %s, status = 'queued' WHERE id = %s",
            (revision_id, document_id)
        )

        # Create reindex job
        job_id = uuid.uuid4()
        await conn.execute(
            """
            INSERT INTO rag_jobs (id, job_type, document_id, revision_id, status, created_at)
            VALUES (%s, 'reindex', %s, %s, 'pending', NOW())
            """,
            (job_id, document_id, revision_id)
        )

    await audit_log_service.log_event(
        action="document.reindex",
        resource_type="document",
        user_id=user_id,
        workspace_id=extra["workspace_id"],
        knowledge_base_id=kb_id,
        resource_id=document_id,
        details={
            "filename": extra["filename"],
            "job_id": str(job_id),
            "revision_id": str(revision_id),
        },
        principal_type="user",
        source="web",
    )

    return ReindexResponse(
        document_id=document_id,
        job_id=str(job_id)
    )


@router.post("/batch-delete", status_code=status.HTTP_202_ACCEPTED)
async def batch_delete_documents(
    request: BatchIdsRequest,
    current_user: dict = Depends(get_current_user)
):
    """Soft-delete a batch of documents with a single audit entry.

    For each id: check editor-or-owner role on the doc's KB, soft-delete the
    row, set status='deleted', and create a 'delete' rag_job. Documents that
    the user can't access, or that don't exist, are skipped and reported in
    the response payload (so the frontend can show a partial-success toast).
    """
    user_id = current_user["id"]
    deleted: list[str] = []
    skipped: list[dict] = []

    async with pool.connection() as conn:
        # Fetch the docs in one query, with their KB id, for permission checks.
        rows = await (await conn.execute(
            """
            SELECT d.id, d.knowledge_base_id
            FROM documents d
            WHERE d.id = ANY(%s::uuid[]) AND d.deleted_at IS NULL
            """,
            (request.document_ids,),
        )).fetchall()
        doc_to_kb = {str(r[0]): str(r[1]) for r in rows}

        # Determine which KBs the user can edit. One check per KB.
        kb_ids = list({doc_to_kb[d] for d in request.document_ids if d in doc_to_kb})
        kb_role_by_id: dict[str, Optional[str]] = {}
        for kb_id in kb_ids:
            kb_role_by_id[kb_id] = await permission_service.get_user_knowledge_base_role(
                user_id, kb_id
            )

        for doc_id in request.document_ids:
            kb_id = doc_to_kb.get(doc_id)
            if not kb_id:
                skipped.append({"id": doc_id, "reason": "not_found"})
                continue
            if kb_role_by_id.get(kb_id) not in ("owner", "editor"):
                skipped.append({"id": doc_id, "reason": "forbidden"})
                continue

            await conn.execute(
                "UPDATE documents SET deleted_at = NOW(), status = 'deleted' WHERE id = %s",
                (doc_id,),
            )
            job_id = uuid.uuid4()
            await conn.execute(
                """
                INSERT INTO rag_jobs (id, job_type, document_id, status, created_at)
                VALUES (%s, 'delete', %s, 'pending', NOW())
                """,
                (job_id, doc_id),
            )
            deleted.append(doc_id)

    # One summary audit row per batch — a 500-doc batch would otherwise
    # write 500 rows. ``details`` JSONB carries the full lists for
    # forensic queries.
    if deleted or skipped:
        await audit_log_service.log_event(
            action="document.batch_delete",
            resource_type="document",
            user_id=user_id,
            details={
                "deleted_count": len(deleted),
                "skipped_count": len(skipped),
                "document_ids": deleted,
                "skipped": skipped,
            },
            principal_type="user",
            source="web",
        )

    return {
        "deleted": deleted,
        "skipped": skipped,
        "deleted_count": len(deleted),
        "skipped_count": len(skipped),
    }


@router.post("/batch-reindex", status_code=status.HTTP_202_ACCEPTED)
async def batch_reindex_documents(
    request: BatchIdsRequest,
    current_user: dict = Depends(get_current_user)
):
    """Reindex a batch of documents; per-id revision + job creation.

    Permission check matches the single-doc reindex endpoint (owner/editor
    on the doc's KB). One audit row per successful reindex.
    """
    user_id = current_user["id"]
    reindexed: list[dict] = []
    skipped: list[dict] = []

    async with pool.connection() as conn:
        rows = await (await conn.execute(
            """
            SELECT d.id, d.knowledge_base_id
            FROM documents d
            WHERE d.id = ANY(%s::uuid[]) AND d.deleted_at IS NULL
            """,
            (request.document_ids,),
        )).fetchall()
        doc_to_kb = {str(r[0]): str(r[1]) for r in rows}

        kb_ids = list({doc_to_kb[d] for d in request.document_ids if d in doc_to_kb})
        kb_role_by_id: dict[str, Optional[str]] = {}
        for kb_id in kb_ids:
            kb_role_by_id[kb_id] = await permission_service.get_user_knowledge_base_role(
                user_id, kb_id
            )

        for doc_id in request.document_ids:
            kb_id = doc_to_kb.get(doc_id)
            if not kb_id:
                skipped.append({"id": doc_id, "reason": "not_found"})
                continue
            if kb_role_by_id.get(kb_id) not in ("owner", "editor"):
                skipped.append({"id": doc_id, "reason": "forbidden"})
                continue

            revision_id = uuid.uuid4()
            await conn.execute(
                """
                INSERT INTO document_revisions (id, document_id, revision_number, status, created_at)
                SELECT %s, %s, COALESCE(MAX(revision_number), 0) + 1, 'pending', NOW()
                FROM document_revisions WHERE document_id = %s
                """,
                (revision_id, doc_id, doc_id),
            )
            await conn.execute(
                "UPDATE documents SET current_revision_id = %s, status = 'queued' WHERE id = %s",
                (revision_id, doc_id),
            )
            job_id = uuid.uuid4()
            await conn.execute(
                """
                INSERT INTO rag_jobs (id, job_type, document_id, revision_id, status, created_at)
                VALUES (%s, 'reindex', %s, %s, 'pending', NOW())
                """,
                (job_id, doc_id, revision_id),
            )
            reindexed.append({"id": doc_id, "job_id": str(job_id)})

    if reindexed or skipped:
        await audit_log_service.log_event(
            action="document.batch_reindex",
            resource_type="document",
            user_id=user_id,
            details={
                "reindexed_count": len(reindexed),
                "skipped_count": len(skipped),
                "items": reindexed,
                "skipped": skipped,
            },
            principal_type="user",
            source="web",
        )

    return {
        "reindexed": reindexed,
        "skipped": skipped,
        "reindexed_count": len(reindexed),
        "skipped_count": len(skipped),
    }


@router.get("/{document_id}/download-url")
async def get_download_url(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get presigned download URL for document"""
    # Read-only operation: any role on the KB (including viewer) is enough.
    # Pre-fix the call passed ``document_id`` where ``knowledge_base_id``
    # was expected, so this endpoint always 403'd.
    _kb_id, role, extra = await _get_doc_with_kb_role(document_id, current_user["id"])
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this document"
        )

    storage_key = extra.get("storage_key")
    if not storage_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )

    url = await cos_storage.create_presigned_download_url(storage_key)

    return {"url": url}