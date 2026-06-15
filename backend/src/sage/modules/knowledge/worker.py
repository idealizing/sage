"""RAG Worker for async document processing"""
import asyncio
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Optional

from sage.core.database import pool
from sage.integrations.storage.cos import cos_storage
from sage.modules.knowledge.services.parser_service import document_parser
from sage.modules.knowledge.services.chunk_service import chunk_service
from sage.modules.knowledge.services.embedding_service import embedding_service
from sage.core.settings import settings

logger = logging.getLogger(__name__)

# Worker configuration
WORKER_ID = settings.rag_worker_id
POLL_INTERVAL = settings.rag_worker_poll_seconds
JOB_LOCK_SECONDS = settings.rag_job_lock_seconds
MAX_ATTEMPTS = settings.rag_job_max_attempts


class RAGWorker:
    """Async RAG document processing worker"""

    def __init__(self):
        self.worker_id = WORKER_ID
        self.running = False

    async def start(self):
        """Start the worker"""
        self.running = True
        logger.info("RAG Worker %s started", self.worker_id)

        while self.running:
            try:
                await self._process_next_job()
            except Exception as e:
                logger.exception("Worker error: %s", e)

            await asyncio.sleep(POLL_INTERVAL)

    async def stop(self):
        """Stop the worker"""
        self.running = False
        logger.info("RAG Worker %s stopped", self.worker_id)

    async def _process_next_job(self):
        """Get and process the next available job"""
        async with pool.connection() as conn:
            # Try to claim a job
            result = await conn.execute(
                """
                SELECT id, job_type, document_id, revision_id, status, attempt_count
                FROM rag_jobs
                WHERE status IN ('pending', 'running')
                  AND available_at <= NOW()
                  AND (locked_by IS NULL OR locked_until < NOW())
                  AND attempt_count < max_attempts
                ORDER BY priority DESC, created_at
                FOR UPDATE SKIP LOCKED
                LIMIT 1
                """
            )
            row = await result.fetchone()

            if not row:
                return  # No jobs available

            job_id, job_type, document_id, revision_id, status, attempt_count = row

            # Mark job as running and claim lock
            await conn.execute(
                """
                UPDATE rag_jobs
                SET status = 'running',
                    locked_by = %s,
                    locked_until = NOW() + INTERVAL '%s seconds',
                    attempt_count = attempt_count + 1,
                    started_at = COALESCE(started_at, NOW()),
                    current_stage = 'processing'
                WHERE id = %s
                """,
                (self.worker_id, JOB_LOCK_SECONDS, job_id)
            )

        # Process based on job type
        try:
            if job_type == "ingest":
                await self._process_ingest(document_id, revision_id, job_id)
            elif job_type == "reindex":
                await self._process_reindex(document_id, revision_id, job_id)
            elif job_type == "delete":
                await self._process_delete(document_id, job_id)
            else:
                raise ValueError(f"Unknown job type: {job_type}")

            # Mark job as succeeded
            await self._complete_job(job_id, "succeeded")

        except Exception as e:
            error_message = str(e)
            logger.exception("Job %s failed: %s", job_id, error_message)

            # Check if should retry
            async with pool.connection() as conn:
                result = await conn.execute(
                    "SELECT attempt_count, max_attempts FROM rag_jobs WHERE id = %s",
                    (job_id,)
                )
                row = await result.fetchone()

                if row and row[0] >= row[1]:
                    # Max attempts reached, mark as dead
                    await self._fail_job(job_id, error_message, status="dead")
                else:
                    # Schedule retry with exponential backoff
                    retry_delay = min(60 * (2 ** row[0]), 3600)  # Max 1 hour
                    await conn.execute(
                        """
                        UPDATE rag_jobs
                        SET status = 'pending',
                            error_message = %s,
                            available_at = NOW() + INTERVAL '%s seconds',
                            locked_by = NULL,
                            locked_until = NULL
                        WHERE id = %s
                        """,
                        (error_message, retry_delay, job_id)
                    )

    async def _process_ingest(self, document_id: str, revision_id: str, job_id: str):
        """Process document ingestion"""
        logger.info("Processing ingest for document %s", document_id)

        # Get document info
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT d.storage_key, d.sha256, d.filename, d.file_type,
                       kb.id as kb_id, kb.workspace_id
                FROM documents d
                JOIN knowledge_bases kb ON kb.id = d.knowledge_base_id
                WHERE d.id = %s
                """,
                (document_id,)
            )
            row = await result.fetchone()
            if not row:
                raise ValueError("Document not found")

            storage_key, sha256, filename, file_type, kb_id, workspace_id = row

        # Update document status
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE documents SET status = 'parsing' WHERE id = %s",
                (document_id,)
            )
            await conn.execute(
                "UPDATE document_revisions SET status = 'processing' WHERE id = %s",
                (revision_id,)
            )

        # Download file from COS
        try:
            file_content = await cos_storage.download_bytes(storage_key)
        except Exception as e:
            logger.exception("Failed to download file: %s", e)
            raise ValueError(f"Failed to download file: {e}")

        # Parse document
        try:
            parse_result = await document_parser.parse(file_content, file_type, revision_id)
        except Exception as e:
            logger.exception("Failed to parse document: %s", e)
            raise ValueError(f"Failed to parse document: {e}")

        # Save sections
        async with pool.connection() as conn:
            for section in parse_result.sections:
                await conn.execute(
                    """
                    INSERT INTO document_sections (
                        id, revision_id, section_index, section_type, title, content,
                        page_start, page_end, section_path, extra_metadata
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (uuid.uuid4(), revision_id, section.section_index,
                     section.section_type, section.title, section.content,
                     section.page_start, section.page_end,
                     json.dumps(section.section_path),
                     json.dumps(section.extra_metadata))
                )

            # Update revision with page count
            await conn.execute(
                """
                UPDATE document_revisions
                SET page_count = %s, parser_version = %s, status = 'chunking'
                WHERE id = %s
                """,
                (parse_result.page_count, parse_result.parser_version, revision_id)
            )

            # Update document status
            await conn.execute(
                "UPDATE documents SET status = 'chunking' WHERE id = %s",
                (document_id,)
            )

            # Update job progress
            await conn.execute(
                """
                UPDATE rag_jobs
                SET progress = 30, current_stage = 'chunking'
                WHERE id = %s
                """,
                (job_id,)
            )

        # Chunk content
        chunk_result = await chunk_service.chunk(parse_result, revision_id)

        # Save chunks to database
        async with pool.connection() as conn:
            # Delete old chunks for this revision if any
            await conn.execute(
                "DELETE FROM rag_chunks_new WHERE revision_id = %s",
                (revision_id,)
            )

            # Prepare chunk data for embedding
            chunk_texts = [chunk.content for chunk in chunk_result.chunks]

            # Generate embeddings
            # Mirror the stage transition on `documents.status` so management
            # UIs (KB list aggregations, document table pills) see the
            # 'embedding' state — previously this value was only on rag_jobs
            # and never surfaced via the doc row.
            await conn.execute(
                "UPDATE documents SET status = 'embedding' WHERE id = %s",
                (document_id,)
            )
            await conn.execute(
                "UPDATE rag_jobs SET progress = 50, current_stage = 'embedding' WHERE id = %s",
                (job_id,)
            )

            if chunk_texts:
                embeddings = await embedding_service.embed_texts(chunk_texts)
            else:
                embeddings = []

            # Save chunks with embeddings
            for i, chunk in enumerate(chunk_result.chunks):
                embedding_vec = embedding_service.vector_to_db_format(
                    embeddings[i] if i < len(embeddings) else []
                )

                await conn.execute(
                    """
                    INSERT INTO rag_chunks_new (
                        id, revision_id, document_id, knowledge_base_id, chunk_index,
                        parent_chunk_id, content, context_content, page_start, page_end,
                        section_path, extra_metadata, embedding, search_text, token_count, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                    """,
                    (uuid.uuid4(), revision_id, document_id, kb_id, chunk.chunk_index,
                     chunk.parent_chunk_id, chunk.content, chunk.context_content,
                     chunk.page_start, chunk.page_end,
                     json.dumps(chunk.section_path) if chunk.section_path else None,
                     json.dumps(chunk.extra_metadata) if chunk.extra_metadata else None,
                     embedding_vec, chunk.search_text, chunk.token_count)
                )

            # Update revision with chunk count
            await conn.execute(
                """
                UPDATE document_revisions
                SET chunk_count = %s, status = 'ready', completed_at = NOW()
                WHERE id = %s
                """,
                (len(chunk_result.chunks), revision_id)
            )

            # Update document status
            await conn.execute(
                "UPDATE documents SET status = 'ready' WHERE id = %s",
                (document_id,)
            )

        logger.info("Ingest complete for document %s: %d chunks",
                    document_id, len(chunk_result.chunks))

    async def _process_reindex(self, document_id: str, revision_id: str, job_id: str):
        """Process document reindex"""
        # Same as ingest but skip duplicate check
        await self._process_ingest(document_id, revision_id, job_id)

    async def _process_delete(self, document_id: str, job_id: str):
        """Process document deletion"""
        logger.info("Processing delete for document %s", document_id)

        async with pool.connection() as conn:
            # Get storage key
            result = await conn.execute(
                "SELECT storage_key FROM documents WHERE id = %s",
                (document_id,)
            )
            row = await result.fetchone()

            if row and row[0]:
                # Delete from COS
                try:
                    await cos_storage.delete(row[0])
                except Exception as e:
                    logger.warning("Failed to delete COS object: %s", e)

            # Update document status
            await conn.execute(
                "UPDATE documents SET status = 'deleted', deleted_at = NOW() WHERE id = %s",
                (document_id,)
            )

        logger.info("Delete complete for document %s", document_id)

    async def _complete_job(self, job_id: str, status: str):
        """Mark job as complete"""
        async with pool.connection() as conn:
            await conn.execute(
                """
                UPDATE rag_jobs
                SET status = %s, progress = 100, current_stage = 'complete',
                    finished_at = NOW(), locked_by = NULL, locked_until = NULL
                WHERE id = %s
                """,
                (status, job_id)
            )

    async def _fail_job(self, job_id: str, error_message: str, status: str = "failed"):
        """Mark job as failed"""
        async with pool.connection() as conn:
            await conn.execute(
                """
                UPDATE rag_jobs
                SET status = %s, error_message = %s, finished_at = NOW(),
                    locked_by = NULL, locked_until = NULL
                WHERE id = %s
                """,
                (status, error_message, job_id)
            )


# Singleton worker instance
rag_worker = RAGWorker()


async def run_worker():
    """Run the worker"""
    await pool.open()
    try:
        await rag_worker.start()
    finally:
        await pool.close()


if __name__ == "__main__":
    asyncio.run(run_worker())