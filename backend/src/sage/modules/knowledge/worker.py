"""Asynchronous ingestion worker for personal knowledge documents."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid

from sage.core.database import pool
from sage.core.settings import settings
from sage.integrations.storage.cos import cos_storage
from sage.modules.knowledge.services.chunk_service import chunk_service
from sage.modules.knowledge.services.embedding_service import embedding_service
from sage.modules.knowledge.services.parser_service import document_parser

logger = logging.getLogger(__name__)


class RAGWorker:
    def __init__(self) -> None:
        self.worker_id = settings.rag_worker_id
        self.running = False

    async def start(self) -> None:
        self.running = True
        logger.info("RAG worker %s started", self.worker_id)
        while self.running:
            try:
                processed = await self._process_next_job()
            except Exception:
                logger.exception("RAG worker polling failed")
                processed = False
            if not processed:
                await asyncio.sleep(settings.rag_worker_poll_seconds)

    async def stop(self) -> None:
        self.running = False

    async def _process_next_job(self) -> bool:
        job = await self._claim_job()
        if not job:
            return False
        job_id, job_type, document_id, revision_id, user_id = job
        try:
            if job_type in {"ingest", "reindex"}:
                if revision_id is None:
                    raise ValueError("ingestion job has no revision")
                await self._process_ingest(
                    str(user_id), str(document_id), str(revision_id), str(job_id)
                )
            elif job_type == "delete":
                await self._process_delete(str(user_id), str(document_id))
            else:
                raise ValueError(f"unsupported job type: {job_type}")
            await self._finish_job(str(job_id))
        except Exception as exc:
            logger.exception("RAG job %s failed", job_id)
            await self._retry_or_fail(
                str(job_id), str(user_id), str(document_id), revision_id, str(exc)[:1000]
            )
        return True

    async def _claim_job(self) -> tuple[object, ...] | None:
        async with pool.connection() as conn:
            async with conn.transaction():
                row = await (await conn.execute(
                    """
                    SELECT j.id, j.job_type, j.document_id, j.revision_id, d.user_id
                    FROM rag_jobs j
                    JOIN documents d ON d.id = j.document_id
                    WHERE j.status IN ('pending', 'running')
                      AND j.available_at <= NOW()
                      AND (j.locked_by IS NULL OR j.locked_until < NOW())
                      AND j.attempt_count < j.max_attempts
                      AND NOT EXISTS (
                          SELECT 1 FROM rag_jobs active
                          WHERE active.document_id = j.document_id
                            AND active.id <> j.id
                            AND active.status = 'running'
                            AND active.locked_until >= NOW()
                      )
                    ORDER BY j.priority DESC, j.created_at
                    FOR UPDATE OF j, d SKIP LOCKED
                    LIMIT 1
                    """
                )).fetchone()
                if not row:
                    return None
                await conn.execute(
                    """
                    UPDATE rag_jobs
                    SET status = 'running', locked_by = %s,
                        locked_until = NOW() + %s * INTERVAL '1 second',
                        attempt_count = attempt_count + 1,
                        started_at = COALESCE(started_at, NOW()),
                        current_stage = 'starting'
                    WHERE id = %s
                    """,
                    (self.worker_id, settings.rag_job_lock_seconds, row[0]),
                )
                return tuple(row)

    async def _process_ingest(
        self,
        user_id: str,
        document_id: str,
        revision_id: str,
        job_id: str,
    ) -> None:
        async with pool.connection() as conn:
            row = await (await conn.execute(
                """
                SELECT storage_key, filename, file_type
                FROM documents
                WHERE id = %s AND user_id = %s AND deleted_at IS NULL
                """,
                (document_id, user_id),
            )).fetchone()
        if not row:
            raise ValueError("document not found")
        storage_key, _filename, file_type = row

        await self._set_stage(user_id, document_id, revision_id, job_id, "parsing", 10)
        file_content = await cos_storage.download_bytes(storage_key)
        parse_result = await document_parser.parse(file_content, file_type, revision_id)

        await self._set_stage(user_id, document_id, revision_id, job_id, "chunking", 35)
        chunk_result = await chunk_service.chunk(parse_result, revision_id)

        await self._set_stage(user_id, document_id, revision_id, job_id, "embedding", 55)
        embeddings = await embedding_service.embed_texts(
            [chunk.content for chunk in chunk_result.chunks]
        )

        async with pool.connection() as conn:
            async with conn.transaction():
                locked = await (await conn.execute(
                    "SELECT 1 FROM documents WHERE id = %s AND user_id = %s FOR UPDATE",
                    (document_id, user_id),
                )).fetchone()
                if not locked:
                    raise ValueError("document owner binding no longer exists")
                await conn.execute("DELETE FROM document_sections WHERE revision_id = %s", (revision_id,))
                # Searchable chunks belong only to the current revision. This
                # replacement is atomic, so a failed reindex keeps old chunks.
                await conn.execute(
                    "DELETE FROM rag_chunks WHERE document_id = %s AND user_id = %s",
                    (document_id, user_id),
                )
                for section in parse_result.sections:
                    await conn.execute(
                        """
                        INSERT INTO document_sections (
                            id, revision_id, section_index, section_type, title,
                            content, page_start, page_end, section_path, extra_metadata
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
                        """,
                        (
                            uuid.uuid4(), revision_id, section.section_index,
                            section.section_type, section.title, section.content,
                            section.page_start, section.page_end,
                            json.dumps(section.section_path, ensure_ascii=False),
                            json.dumps(section.extra_metadata, ensure_ascii=False),
                        ),
                    )
                for index, chunk in enumerate(chunk_result.chunks):
                    vector = embedding_service.vector_to_db_format(embeddings[index])
                    await conn.execute(
                        """
                        INSERT INTO rag_chunks (
                            id, user_id, revision_id, document_id, chunk_index,
                            content, context_content, page_start, page_end,
                            section_path, extra_metadata, embedding, search_text,
                            token_count, created_at
                        ) VALUES (
                            %s, %s, %s, %s, %s, %s, %s, %s, %s,
                            %s::jsonb, %s::jsonb, %s::halfvec, %s, %s, NOW()
                        )
                        """,
                        (
                            uuid.uuid4(), user_id, revision_id, document_id,
                            chunk.chunk_index, chunk.content, chunk.context_content,
                            chunk.page_start, chunk.page_end,
                            json.dumps(chunk.section_path or [], ensure_ascii=False),
                            json.dumps(chunk.extra_metadata or {}, ensure_ascii=False),
                            vector, chunk.search_text, chunk.token_count,
                        ),
                    )
                await conn.execute(
                    """
                    UPDATE document_revisions
                    SET parser_version = %s, chunker_version = %s,
                        embedding_model = %s, embedding_dimensions = %s,
                        status = 'ready', page_count = %s, chunk_count = %s,
                        error_code = NULL, error_message = NULL, completed_at = NOW()
                    WHERE id = %s AND document_id = %s
                    """,
                    (
                        parse_result.parser_version, chunk_result.chunker_version,
                        embedding_service.model_id, embedding_service.dimensions,
                        parse_result.page_count, len(chunk_result.chunks),
                        revision_id, document_id,
                    ),
                )
                await conn.execute(
                    """
                    UPDATE documents
                    SET status = 'ready', current_revision_id = %s,
                        updated_at = NOW()
                    WHERE id = %s AND user_id = %s
                    """,
                    (revision_id, document_id, user_id),
                )

    async def _process_delete(self, user_id: str, document_id: str) -> None:
        async with pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT storage_key FROM documents WHERE id = %s AND user_id = %s",
                (document_id, user_id),
            )).fetchone()
        if not row:
            raise ValueError("document not found")
        if row[0] and not await cos_storage.delete(row[0]):
            raise RuntimeError("object storage deletion failed")
        async with pool.connection() as conn:
            async with conn.transaction():
                await conn.execute(
                    "DELETE FROM rag_chunks WHERE document_id = %s AND user_id = %s",
                    (document_id, user_id),
                )
                await conn.execute(
                    """
                    DELETE FROM document_sections s
                    USING document_revisions r, documents d
                    WHERE s.revision_id = r.id
                      AND r.document_id = d.id
                      AND d.id = %s AND d.user_id = %s
                    """,
                    (document_id, user_id),
                )
                await conn.execute(
                    """
                    UPDATE documents
                    SET status = 'deleted', deleted_at = NOW(), updated_at = NOW()
                    WHERE id = %s AND user_id = %s
                    """,
                    (document_id, user_id),
                )

    @staticmethod
    async def _set_stage(
        user_id: str,
        document_id: str,
        revision_id: str,
        job_id: str,
        stage: str,
        progress: int,
    ) -> None:
        document_status = stage if stage in {"parsing", "chunking", "embedding"} else "parsing"
        async with pool.connection() as conn:
            async with conn.transaction():
                await conn.execute(
                    """
                    UPDATE documents SET status = %s, updated_at = NOW()
                    WHERE id = %s AND user_id = %s
                    """,
                    (document_status, document_id, user_id),
                )
                await conn.execute(
                    "UPDATE document_revisions SET status = 'processing' WHERE id = %s",
                    (revision_id,),
                )
                await conn.execute(
                    """
                    UPDATE rag_jobs
                    SET current_stage = %s, progress = %s,
                        locked_until = NOW() + %s * INTERVAL '1 second'
                    WHERE id = %s
                    """,
                    (stage, progress, settings.rag_job_lock_seconds, job_id),
                )

    @staticmethod
    async def _finish_job(job_id: str) -> None:
        async with pool.connection() as conn:
            await conn.execute(
                """
                UPDATE rag_jobs
                SET status = 'succeeded', progress = 100, current_stage = 'complete',
                    finished_at = NOW(), locked_by = NULL, locked_until = NULL,
                    error_code = NULL, error_message = NULL
                WHERE id = %s
                """,
                (job_id,),
            )

    @staticmethod
    async def _retry_or_fail(
        job_id: str,
        user_id: str,
        document_id: str,
        revision_id: object,
        error_message: str,
    ) -> None:
        async with pool.connection() as conn:
            async with conn.transaction():
                row = await (await conn.execute(
                    "SELECT attempt_count, max_attempts FROM rag_jobs WHERE id = %s",
                    (job_id,),
                )).fetchone()
                is_dead = not row or int(row[0]) >= int(row[1])
                if is_dead:
                    await conn.execute(
                        """
                        UPDATE rag_jobs
                        SET status = 'dead', error_message = %s, finished_at = NOW(),
                            locked_by = NULL, locked_until = NULL
                        WHERE id = %s
                        """,
                        (error_message, job_id),
                    )
                    await conn.execute(
                        """
                        UPDATE documents SET status = 'failed', updated_at = NOW()
                        WHERE id = %s AND user_id = %s
                        """,
                        (document_id, user_id),
                    )
                    if revision_id:
                        await conn.execute(
                            """
                            UPDATE document_revisions
                            SET status = 'failed', error_message = %s, completed_at = NOW()
                            WHERE id = %s
                            """,
                            (error_message, revision_id),
                        )
                else:
                    delay = min(60 * (2 ** int(row[0])), 3600)
                    await conn.execute(
                        """
                        UPDATE rag_jobs
                        SET status = 'pending', error_message = %s,
                            available_at = NOW() + %s * INTERVAL '1 second',
                            locked_by = NULL, locked_until = NULL
                        WHERE id = %s
                        """,
                        (error_message, delay, job_id),
                    )


rag_worker = RAGWorker()


async def run_worker() -> None:
    await pool.open()
    try:
        await rag_worker.start()
    finally:
        await pool.close()


if __name__ == "__main__":
    asyncio.run(run_worker())
