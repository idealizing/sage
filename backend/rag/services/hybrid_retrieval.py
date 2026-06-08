"""Hybrid retrieval service combining vector and full-text search"""
import os
import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import math

from db.connection import pool
from rag.services.embedding_service import embedding_service
from rag.services.chinese_tokenizer import chinese_tokenizer


# Retrieval configuration
VECTOR_WEIGHT = float(os.getenv("RAG_VECTOR_WEIGHT", "0.5"))
FULLTEXT_WEIGHT = float(os.getenv("RAG_FULLTEXT_WEIGHT", "0.5"))
RRF_K = int(os.getenv("RAG_RRF_K", "60"))
TOP_K = int(os.getenv("RAG_TOP_K", "10"))
MAX_CANDIDATES = int(os.getenv("RAG_MAX_CANDIDATES", "100"))


@dataclass
class SearchChunk:
    """Search result chunk"""
    chunk_id: str
    document_id: str
    knowledge_base_id: str
    content: str
    context_content: str
    page_start: int
    page_end: int
    section_path: List[str]
    score: float
    search_type: str  # vector, fulltext, or hybrid


@dataclass
class SearchResult:
    """Search result with chunks and metadata"""
    chunks: List[SearchChunk]
    total: int
    query_time_ms: float
    search_types: List[str]


class HybridRetrievalService:
    """Hybrid retrieval combining vector and full-text search"""

    def __init__(self):
        self.vector_weight = VECTOR_WEIGHT
        self.fulltext_weight = FULLTEXT_WEIGHT
        self.rrf_k = RRF_K
        self.top_k = TOP_K
        self.max_candidates = MAX_CANDIDATES

    async def search(
        self,
        query: str,
        knowledge_base_ids: List[str],
        filters: Optional[Dict[str, Any]] = None,
        top_k: int = None,
        search_types: List[str] = None
    ) -> SearchResult:
        """Hybrid search with vector + full-text"""
        import time
        start_time = time.time()

        if search_types is None:
            search_types = ["vector", "fulltext"]

        if top_k is None:
            top_k = self.top_k

        # Execute searches in parallel
        results = {}

        if "vector" in search_types:
            vector_results = await self._vector_search(
                query, knowledge_base_ids, filters, self.max_candidates
            )
            results["vector"] = vector_results
        else:
            results["vector"] = []

        if "fulltext" in search_types:
            fulltext_results = await self._fulltext_search(
                query, knowledge_base_ids, filters, self.max_candidates
            )
            results["fulltext"] = fulltext_results
        else:
            results["fulltext"] = []

        # Apply RRF to combine results
        combined = self._reciprocal_rank_fusion(
            results["vector"],
            results["fulltext"]
        )

        # Apply hybrid scoring if both methods returned results
        if results["vector"] and results["fulltext"]:
            combined = self._hybrid_score(combined)

        # Limit to top_k
        final_chunks = combined[:top_k]

        query_time_ms = int((time.time() - start_time) * 1000)

        return SearchResult(
            chunks=final_chunks,
            total=len(final_chunks),
            query_time_ms=query_time_ms,
            search_types=search_types
        )

    async def _vector_search(
        self,
        query: str,
        knowledge_base_ids: List[str],
        filters: Optional[Dict[str, Any]],
        limit: int
    ) -> List[SearchChunk]:
        """Vector similarity search"""
        # Embed query
        query_embedding = await embedding_service.embed_query(query)
        embedding_json = json.dumps(query_embedding)

        # Build filter conditions
        kb_filter = "AND knowledge_base_id = ANY(%s)"
        extra_filters = ""
        params = [kb_filter, knowledge_base_ids]

        if filters:
            if filters.get("document_id"):
                extra_filters += " AND document_id = %s"
                params.append(filters["document_id"])

        async with pool.connection() as conn:
            # For JSONB stored vectors, calculate cosine similarity manually
            # This is an approximation but works with JSONB storage
            result = await conn.execute(
                f"""
                SELECT id, document_id, knowledge_base_id, content, context_content,
                       page_start, page_end, section_path,
                       (
                         -- Cosine similarity: dot product / (norm_a * norm_b)
                         (SELECT SUM(a * b) FROM
                           UNNEST(embedding::float[]) a,
                           UNNEST(%s::float[]) b
                         ) /
                         NULLIF(
                           (SELECT SQRT(SUM(a * a)) FROM UNNEST(embedding::float[]) a) *
                           (SELECT SQRT(SUM(a * a)) FROM UNNEST(%s::float[]) a),
                           0
                         )
                       ) as similarity
                FROM rag_chunks_new
                WHERE embedding IS NOT NULL
                  AND knowledge_base_id = ANY(%s)
                  {extra_filters}
                ORDER BY similarity DESC
                LIMIT {limit}
                """,
                [embedding_json, embedding_json, knowledge_base_ids] + (
                    [filters["document_id"]] if filters and filters.get("document_id") else []
                )
            )
            rows = await result.fetchall()

        chunks = []
        for row in rows:
            chunks.append(SearchChunk(
                chunk_id=str(row[0]),
                document_id=str(row[1]),
                knowledge_base_id=str(row[2]),
                content=row[3],
                context_content=row[4] or "",
                page_start=row[5] or 1,
                page_end=row[6] or 1,
                section_path=json.loads(row[7]) if row[7] else [],
                score=float(row[8]),
                search_type="vector"
            ))

        return chunks

    async def _fulltext_search(
        self,
        query: str,
        knowledge_base_ids: List[str],
        filters: Optional[Dict[str, Any]],
        limit: int
    ) -> List[SearchChunk]:
        """Full-text search using PostgreSQL tsvector"""
        # Tokenize query for Chinese
        query_tokens = chinese_tokenizer.tokenize(query)
        ts_query = " & ".join(query_tokens) if query_tokens else query

        # Build filter conditions
        extra_filters = ""
        params = [knowledge_base_ids]

        if filters:
            if filters.get("document_id"):
                extra_filters += " AND document_id = %s"
                params.append(filters["document_id"])

        async with pool.connection() as conn:
            # Use pg_trgm for similarity search
            result = await conn.execute(
                f"""
                SELECT id, document_id, knowledge_base_id, content, context_content,
                       page_start, page_end, section_path,
                       similarity(search_text, %s) as score
                FROM rag_chunks_new
                WHERE knowledge_base_id = ANY(%s)
                  AND search_text %% %s
                  {extra_filters}
                ORDER BY similarity(search_text, %s) DESC
                LIMIT {limit}
                """,
                [query, knowledge_base_ids, query, query] + (
                    [filters["document_id"]] if filters and filters.get("document_id") else []
                )
            )
            rows = await result.fetchall()

        chunks = []
        for row in rows:
            chunks.append(SearchChunk(
                chunk_id=str(row[0]),
                document_id=str(row[1]),
                knowledge_base_id=str(row[2]),
                content=row[3],
                context_content=row[4] or "",
                page_start=row[5] or 1,
                page_end=row[6] or 1,
                section_path=json.loads(row[7]) if row[7] else [],
                score=float(row[8]),
                search_type="fulltext"
            ))

        return chunks

    def _reciprocal_rank_fusion(
        self,
        vector_results: List[SearchChunk],
        fulltext_results: List[SearchChunk]
    ) -> List[SearchChunk]:
        """Apply Reciprocal Rank Fusion to combine results"""
        chunk_scores: Dict[str, SearchChunk] = {}

        # Score vector results
        for rank, chunk in enumerate(vector_results):
            score = 1.0 / (self.rrf_k + rank + 1)
            if chunk.chunk_id in chunk_scores:
                chunk_scores[chunk.chunk_id].score += score
            else:
                chunk_scores[chunk.chunk_id] = SearchChunk(
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    knowledge_base_id=chunk.knowledge_base_id,
                    content=chunk.content,
                    context_content=chunk.context_content,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    section_path=chunk.section_path,
                    score=score,
                    search_type="hybrid"
                )

        # Score fulltext results
        for rank, chunk in enumerate(fulltext_results):
            score = 1.0 / (self.rrf_k + rank + 1)
            if chunk.chunk_id in chunk_scores:
                chunk_scores[chunk.chunk_id].score += score
            else:
                chunk_scores[chunk.chunk_id] = SearchChunk(
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    knowledge_base_id=chunk.knowledge_base_id,
                    content=chunk.content,
                    context_content=chunk.context_content,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    section_path=chunk.section_path,
                    score=score,
                    search_type="hybrid"
                )

        # Sort by combined RRF score
        sorted_chunks = sorted(
            chunk_scores.values(),
            key=lambda x: x.score,
            reverse=True
        )

        return sorted_chunks

    def _hybrid_score(self, chunks: List[SearchChunk]) -> List[SearchChunk]:
        """Apply hybrid scoring with vector and fulltext weights"""
        # Get max scores for normalization
        max_vector_score = max((c.score for c in chunks if c.search_type == "vector"), default=1.0)
        max_fulltext_score = max((c.score for c in chunks if c.search_type == "fulltext"), default=1.0)

        for chunk in chunks:
            # Normalize scores (avoid division by zero)
            norm_vector = chunk.score / max_vector_score if max_vector_score > 0 else 0
            norm_fulltext = chunk.score / max_fulltext_score if max_fulltext_score > 0 else 0

            # Apply weights
            chunk.score = (
                norm_vector * self.vector_weight +
                norm_fulltext * self.fulltext_weight
            )

        # Re-sort by hybrid score
        return sorted(chunks, key=lambda x: x.score, reverse=True)


# Singleton instance
hybrid_retrieval = HybridRetrievalService()