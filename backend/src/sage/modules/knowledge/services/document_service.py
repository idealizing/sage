"""Personal document lifecycle operations shared by the HTTP transport."""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass

from psycopg.errors import UniqueViolation

from sage.core.database import pool
from sage.integrations.storage.cos import cos_storage
from sage.modules.knowledge.services.audit_log_service import audit_log_service
from sage.modules.knowledge.services.knowledge_service import DocumentInfo, ResourceNotFound

logger = logging.getLogger(__name__)


class DuplicateDocument(Exception):
    pass


class DocumentStorageError(Exception):
    pass


@dataclass(slots=True)
class KnowledgeSummaryInfo:
    total_documents: int
    ready_documents: int
    processing_documents: int
    failed_documents: int
    total_chunks: int
    total_size_bytes: int


@dataclass(slots=True)
class DocumentListPage:
    items: list[DocumentInfo]
    total: int
    page: int
    page_size: int


@dataclass(slots=True)
class UploadResult:
    document_id: str
    job_id: str
    status: str = "queued"


@dataclass(slots=True)
class ReindexResult:
    document_id: str
    revision_id: str
    job_id: str


@dataclass(slots=True)
class DeleteResult:
    document_id: str
    job_id: str
    status: str = "deleting"


class DocumentService:
    async def summary(self, user_id: str) -> KnowledgeSummaryInfo:
        async with pool.connection() as conn:
            row = await (await conn.execute(
                """
                SELECT COUNT(*),
                       COUNT(*) FILTER (WHERE status = 'ready'),
                       COUNT(*) FILTER (
                           WHERE status IN ('uploading','queued','parsing','chunking','embedding')
                       ),
                       COUNT(*) FILTER (WHERE status = 'failed'),
                       COALESCE(SUM(file_size), 0)
                FROM documents
                WHERE user_id = %s AND deleted_at IS NULL
                """,
                (user_id,),
            )).fetchone()
            chunk_row = await (await conn.execute(
                "SELECT COUNT(*) FROM rag_chunks WHERE user_id = %s",
                (user_id,),
            )).fetchone()
        return KnowledgeSummaryInfo(
            total_documents=int(row[0]),
            ready_documents=int(row[1]),
            processing_documents=int(row[2]),
            failed_documents=int(row[3]),
            total_size_bytes=int(row[4]),
            total_chunks=int(chunk_row[0]) if chunk_row else 0,
        )

    async def list(
        self,
        user_id: str,
        *,
        search: str | None,
        status: str | None,
        page: int,
        page_size: int,
    ) -> DocumentListPage:
        clauses = ["d.user_id = %s", "d.deleted_at IS NULL"]
        params: list[object] = [user_id]
        if search:
            clauses.append("d.filename ILIKE %s")
            params.append(f"%{search.strip()}%")
        if status:
            clauses.append("d.status = %s")
            params.append(status)
        where = " AND ".join(clauses)
        async with pool.connection() as conn:
            total_row = await (await conn.execute(
                f"SELECT COUNT(*) FROM documents d WHERE {where}",
                params,
            )).fetchone()
            rows = await (await conn.execute(
                f"""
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
                WHERE {where}
                ORDER BY d.created_at DESC
                LIMIT %s OFFSET %s
                """,
                [*params, page_size, (page - 1) * page_size],
            )).fetchall()
        return DocumentListPage(
            items=[self._document(row) for row in rows],
            total=int(total_row[0]) if total_row else 0,
            page=page,
            page_size=page_size,
        )

    async def upload(
        self,
        user_id: str,
        *,
        filename: str,
        file_type: str,
        mime_type: str | None,
        content: bytes,
    ) -> UploadResult:
        sha256 = hashlib.sha256(content).hexdigest()
        async with pool.connection() as conn:
            duplicate = await (await conn.execute(
                """
                SELECT 1 FROM documents
                WHERE user_id = %s AND sha256 = %s AND deleted_at IS NULL
                """,
                (user_id, sha256),
            )).fetchone()
        if duplicate:
            raise DuplicateDocument

        document_id = uuid.uuid4()
        revision_id = uuid.uuid4()
        job_id = uuid.uuid4()
        try:
            storage_key = await cos_storage.upload_bytes(
                content,
                user_id=user_id,
                document_id=str(document_id),
                sha256=sha256,
                filename=filename,
                content_type=mime_type,
            )
        except Exception as exc:
            logger.exception("document upload failed", extra={"user_id": user_id})
            raise DocumentStorageError("upload failed") from exc

        try:
            async with pool.connection() as conn:
                async with conn.transaction():
                    await conn.execute(
                        """
                        INSERT INTO documents (
                            id, user_id, filename, file_type, mime_type, file_size,
                            sha256, storage_provider, storage_key, status,
                            created_at, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'cos', %s, 'queued', NOW(), NOW())
                        """,
                        (
                            document_id, user_id, filename, file_type, mime_type,
                            len(content), sha256, storage_key,
                        ),
                    )
                    await conn.execute(
                        """
                        INSERT INTO document_revisions (
                            id, document_id, revision_number, status, created_at
                        ) VALUES (%s, %s, 1, 'pending', NOW())
                        """,
                        (revision_id, document_id),
                    )
                    await conn.execute(
                        "UPDATE documents SET current_revision_id = %s WHERE id = %s AND user_id = %s",
                        (revision_id, document_id, user_id),
                    )
                    await conn.execute(
                        """
                        INSERT INTO rag_jobs (
                            id, job_type, document_id, revision_id, status, created_at, available_at
                        ) VALUES (%s, 'ingest', %s, %s, 'pending', NOW(), NOW())
                        """,
                        (job_id, document_id, revision_id),
                    )
        except UniqueViolation as exc:
            await self._compensate_storage(storage_key)
            raise DuplicateDocument from exc
        except Exception as exc:
            await self._compensate_storage(storage_key)
            logger.exception("document metadata creation failed", extra={"user_id": user_id})
            raise

        await audit_log_service.log_event(
            action="knowledge.upload",
            resource_type="document",
            resource_id=str(document_id),
            user_id=user_id,
            details={"filename": filename, "file_size": len(content)},
        )
        return UploadResult(document_id=str(document_id), job_id=str(job_id))

    async def delete(self, user_id: str, document_id: str) -> DeleteResult:
        job_id = uuid.uuid4()
        async with pool.connection() as conn:
            async with conn.transaction():
                row = await (await conn.execute(
                    """
                    UPDATE documents
                    SET status = 'deleting', updated_at = NOW()
                    WHERE id = %s AND user_id = %s AND deleted_at IS NULL
                    RETURNING id
                    """,
                    (document_id, user_id),
                )).fetchone()
                if not row:
                    raise ResourceNotFound
                await conn.execute(
                    """
                    INSERT INTO rag_jobs (id, job_type, document_id, status, created_at, available_at)
                    VALUES (%s, 'delete', %s, 'pending', NOW(), NOW())
                    """,
                    (job_id, document_id),
                )
        return DeleteResult(document_id=document_id, job_id=str(job_id))

    async def reindex(self, user_id: str, document_id: str) -> ReindexResult:
        revision_id = uuid.uuid4()
        job_id = uuid.uuid4()
        async with pool.connection() as conn:
            async with conn.transaction():
                document = await (await conn.execute(
                    """
                    SELECT id FROM documents
                    WHERE id = %s AND user_id = %s AND deleted_at IS NULL
                    FOR UPDATE
                    """,
                    (document_id, user_id),
                )).fetchone()
                if not document:
                    raise ResourceNotFound
                row = await (await conn.execute(
                    """
                    SELECT COALESCE(MAX(r.revision_number), 0)
                    FROM document_revisions r
                    WHERE r.document_id = %s
                    """,
                    (document_id,),
                )).fetchone()
                await conn.execute(
                    """
                    INSERT INTO document_revisions (
                        id, document_id, revision_number, status, created_at
                    ) VALUES (%s, %s, %s, 'pending', NOW())
                    """,
                    (revision_id, document_id, int(row[0]) + 1),
                )
                await conn.execute(
                    """
                    INSERT INTO rag_jobs (
                        id, job_type, document_id, revision_id, status, created_at, available_at
                    ) VALUES (%s, 'reindex', %s, %s, 'pending', NOW(), NOW())
                    """,
                    (job_id, document_id, revision_id),
                )
                await conn.execute(
                    """
                    UPDATE documents SET status = 'queued', updated_at = NOW()
                    WHERE id = %s AND user_id = %s
                    """,
                    (document_id, user_id),
                )
        return ReindexResult(
            document_id=document_id,
            revision_id=str(revision_id),
            job_id=str(job_id),
        )

    @staticmethod
    def _document(row: tuple[object, ...]) -> DocumentInfo:
        return DocumentInfo(
            id=str(row[0]),
            filename=str(row[1]),
            file_type=str(row[2]),
            mime_type=str(row[3]) if row[3] else None,
            file_size=int(row[4]),
            status=str(row[5]),
            current_revision_id=str(row[6]) if row[6] else None,
            created_at=row[7],
            updated_at=row[8],
            page_count=int(row[9]) if row[9] is not None else None,
            chunk_count=int(row[10]),
            error_message=str(row[11]) if row[11] else None,
            job_status=str(row[12]) if row[12] else None,
            job_progress=int(row[13]) if row[13] is not None else None,
        )

    @staticmethod
    async def _compensate_storage(storage_key: str) -> None:
        if not await cos_storage.delete(storage_key):
            logger.error("COS compensation failed", extra={"storage_key": storage_key})


document_service = DocumentService()
