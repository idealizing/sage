"""User-bounded vector/full-text retrieval with reciprocal-rank fusion."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass

from sage.core.database import pool
from sage.core.settings import settings
from sage.modules.knowledge.services.chinese_tokenizer import chinese_tokenizer
from sage.modules.knowledge.services.embedding_service import embedding_service

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class SearchChunk:
    chunk_id: str
    document_id: str
    content: str
    context_content: str
    page_start: int | None
    page_end: int | None
    section_path: list[str]
    score: float
    search_type: str


@dataclass(slots=True)
class SearchResult:
    chunks: list[SearchChunk]
    total: int
    query_time_ms: float
    vector_results: int
    text_results: int


class HybridRetrievalService:
    def __init__(self) -> None:
        self.rrf_k = settings.rag_rrf_k
        self.default_top_k = settings.rag_top_k
        self.max_candidates = settings.rag_max_candidates

    async def search(
        self,
        query: str,
        *,
        user_id: str,
        top_k: int | None = None,
        document_id: str | None = None,
    ) -> SearchResult:
        started = time.perf_counter()
        limit = min(max(top_k or self.default_top_k, 1), 20)
        vector_result, text_result = await asyncio.gather(
            self._vector_search(query, user_id, document_id, self.max_candidates),
            self._fulltext_search(query, user_id, document_id, self.max_candidates),
            return_exceptions=True,
        )
        vector_chunks = self._unwrap(vector_result, "vector")
        text_chunks = self._unwrap(text_result, "full-text")
        fused = self._rrf(vector_chunks, text_chunks)[:limit]
        return SearchResult(
            chunks=fused,
            total=len(fused),
            query_time_ms=(time.perf_counter() - started) * 1000,
            vector_results=len(vector_chunks),
            text_results=len(text_chunks),
        )

    @staticmethod
    def _unwrap(value: object, search_name: str) -> list[SearchChunk]:
        if isinstance(value, BaseException):
            logger.warning("%s retrieval failed: %s", search_name, value)
            return []
        return value if isinstance(value, list) else []

    async def _vector_search(
        self,
        query: str,
        user_id: str,
        document_id: str | None,
        limit: int,
    ) -> list[SearchChunk]:
        query_vector = embedding_service.vector_to_db_format(
            await embedding_service.embed_query(query)
        )
        document_clause = " AND c.document_id = %s" if document_id else ""
        params: list[object] = [query_vector, user_id]
        if document_id:
            params.append(document_id)
        params.extend([query_vector, limit])
        async with pool.connection() as conn:
            rows = await (await conn.execute(
                f"""
                SELECT c.id, c.document_id, c.content, c.context_content,
                       c.page_start, c.page_end, c.section_path,
                       1 - (c.embedding <=> %s::halfvec) AS score
                FROM rag_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE c.user_id = %s
                  AND c.embedding IS NOT NULL
                  AND d.deleted_at IS NULL
                  AND d.status = 'ready'
                  AND d.current_revision_id = c.revision_id
                  {document_clause}
                ORDER BY c.embedding <=> %s::halfvec
                LIMIT %s
                """,
                params,
            )).fetchall()
        return [self._row_to_chunk(row, "vector") for row in rows]

    async def _fulltext_search(
        self,
        query: str,
        user_id: str,
        document_id: str | None,
        limit: int,
    ) -> list[SearchChunk]:
        tokens = chinese_tokenizer.tokenize(query)
        normalized = " ".join(tokens) if tokens else query
        document_clause = " AND c.document_id = %s" if document_id else ""
        params: list[object] = [normalized, query, user_id, normalized, query]
        if document_id:
            params.append(document_id)
        params.extend([normalized, query, limit])
        async with pool.connection() as conn:
            rows = await (await conn.execute(
                f"""
                SELECT c.id, c.document_id, c.content, c.context_content,
                       c.page_start, c.page_end, c.section_path,
                       GREATEST(
                           ts_rank_cd(c.search_vector, plainto_tsquery('simple', %s)),
                           similarity(COALESCE(c.search_text, ''), %s)
                       ) AS score
                FROM rag_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE c.user_id = %s
                  AND d.deleted_at IS NULL
                  AND d.status = 'ready'
                  AND d.current_revision_id = c.revision_id
                  AND (
                      c.search_vector @@ plainto_tsquery('simple', %s)
                      OR similarity(COALESCE(c.search_text, ''), %s) > 0.05
                  )
                  {document_clause}
                ORDER BY GREATEST(
                    ts_rank_cd(c.search_vector, plainto_tsquery('simple', %s)),
                    similarity(COALESCE(c.search_text, ''), %s)
                ) DESC
                LIMIT %s
                """,
                params,
            )).fetchall()
        return [self._row_to_chunk(row, "fulltext") for row in rows]

    @staticmethod
    def _row_to_chunk(row: tuple[object, ...], search_type: str) -> SearchChunk:
        section_path = row[6]
        if isinstance(section_path, str):
            try:
                section_path = json.loads(section_path)
            except json.JSONDecodeError:
                section_path = []
        return SearchChunk(
            chunk_id=str(row[0]),
            document_id=str(row[1]),
            content=str(row[2]),
            context_content=str(row[3] or ""),
            page_start=int(row[4]) if row[4] is not None else None,
            page_end=int(row[5]) if row[5] is not None else None,
            section_path=section_path if isinstance(section_path, list) else [],
            score=float(row[7] or 0),
            search_type=search_type,
        )

    def _rrf(
        self,
        vector_results: list[SearchChunk],
        text_results: list[SearchChunk],
    ) -> list[SearchChunk]:
        by_id: dict[str, SearchChunk] = {}
        scores: dict[str, float] = {}
        sources: dict[str, set[str]] = {}
        for source, chunks in (("vector", vector_results), ("fulltext", text_results)):
            for rank, chunk in enumerate(chunks, start=1):
                by_id.setdefault(chunk.chunk_id, chunk)
                scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0) + 1 / (self.rrf_k + rank)
                sources.setdefault(chunk.chunk_id, set()).add(source)
        fused: list[SearchChunk] = []
        for chunk_id, chunk in by_id.items():
            chunk.score = scores[chunk_id]
            chunk.search_type = "hybrid" if len(sources[chunk_id]) > 1 else next(iter(sources[chunk_id]))
            fused.append(chunk)
        return sorted(fused, key=lambda item: item.score, reverse=True)


hybrid_retrieval = HybridRetrievalService()
