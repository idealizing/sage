"""Document upload and management API"""
import hashlib
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Query
from pydantic import BaseModel, Field
from datetime import datetime

from sage.modules.auth import get_current_user
from sage.core.database import pool
from sage.integrations.storage.cos import cos_storage
from sage.modules.knowledge.services.permission_service import permission_service

router = APIRouter(prefix="/documents", tags=["documents"])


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

    return UploadResponse(
        document_id=str(document_id),
        job_id=str(job_id),
        status="queued"
    )


@router.get("/knowledge-bases/{knowledge_base_id}/documents", response_model=List[DocumentResponse])
async def list_documents(
    knowledge_base_id: str,
    current_user: dict = Depends(get_current_user)
):
    """List documents in a knowledge base"""
    # Check access
    if not await permission_service.can_access_knowledge_base(current_user["id"], knowledge_base_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this knowledge base"
        )

    async with pool.connection() as conn:
        result = await conn.execute(
            """
            SELECT id, knowledge_base_id, filename, file_type, mime_type,
                   file_size, status, created_at
            FROM documents
            WHERE knowledge_base_id = %s AND deleted_at IS NULL
            ORDER BY created_at DESC
            """,
            (knowledge_base_id,)
        )
        rows = await result.fetchall()

    return [
        DocumentResponse(
            id=str(row[0]),
            knowledge_base_id=str(row[1]),
            filename=row[2],
            file_type=row[3],
            mime_type=row[4],
            file_size=row[5],
            status=row[6],
            created_at=row[7]
        )
        for row in rows
    ]


@router.get("/{document_id}", response_model=DocumentStatusResponse)
async def get_document(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get document status"""
    async with pool.connection() as conn:
        # Get document info
        result = await conn.execute(
            """
            SELECT d.id, d.knowledge_base_id, d.filename, d.file_type,
                   d.status, d.current_revision_id, d.created_at,
                   r.status as revision_status, r.error_message,
                   j.status as job_status, j.progress
            FROM documents d
            LEFT JOIN document_revisions r ON r.id = d.current_revision_id
            LEFT JOIN rag_jobs j ON j.document_id = d.id AND j.status IN ('pending', 'running')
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

    # Check access
    if not await permission_service.can_access_knowledge_base(current_user["id"], str(row[1])):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this document"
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
    # Check permission (owner or editor)
    role = await permission_service.get_user_knowledge_base_role(current_user["id"], document_id)
    if role not in ["owner", "editor"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No permission to delete this document"
        )

    async with pool.connection() as conn:
        # Get document info
        result = await conn.execute(
            "SELECT id, storage_key FROM documents WHERE id = %s",
            (document_id,)
        )
        row = await result.fetchone()

        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )

        # Soft delete
        await conn.execute(
            "UPDATE documents SET deleted_at = NOW(), status = 'deleted' WHERE id = %s",
            (document_id,)
        )

        # Create delete job
        job_id = uuid.uuid4()
        await conn.execute(
            """
            INSERT INTO rag_jobs (id, job_type, document_id, status, created_at)
            VALUES (%s, 'delete', %s, 'pending', NOW())
            """,
            (job_id, document_id)
        )

    return {"message": "Document deletion queued", "job_id": str(job_id)}


@router.post("/{document_id}/reindex", response_model=ReindexResponse)
async def reindex_document(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Reindex a document"""
    # Check permission (owner or editor)
    role = await permission_service.get_user_knowledge_base_role(current_user["id"], document_id)
    if role not in ["owner", "editor"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No permission to reindex this document"
        )

    async with pool.connection() as conn:
        # Check document exists
        result = await conn.execute(
            "SELECT id, current_revision_id FROM documents WHERE id = %s AND deleted_at IS NULL",
            (document_id,)
        )
        row = await result.fetchone()

        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )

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

    return ReindexResponse(
        document_id=document_id,
        job_id=str(job_id)
    )


@router.get("/{document_id}/download-url")
async def get_download_url(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get presigned download URL for document"""
    # Check access
    if not await permission_service.can_access_knowledge_base(current_user["id"], document_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this document"
        )

    async with pool.connection() as conn:
        result = await conn.execute(
            "SELECT storage_key FROM documents WHERE id = %s AND deleted_at IS NULL",
            (document_id,)
        )
        row = await result.fetchone()

    if not row or not row[0]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )

    url = await cos_storage.create_presigned_download_url(row[0])

    return {"url": url}