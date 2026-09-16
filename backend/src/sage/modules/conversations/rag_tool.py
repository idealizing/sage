"""Model tool for searching the current principal's personal knowledge."""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from sage.core.database import pool
from sage.modules.knowledge.services.knowledge_service import knowledge_service
from sage.modules.knowledge.services.principal import Principal

logger = logging.getLogger(__name__)


class PersonalKnowledgeSearchInput(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(5, ge=1, le=5)


class CitationCollector:
    def __init__(self) -> None:
        self._seen: set[str] = set()
        self.items: list[dict[str, Any]] = []

    def add(self, citation: dict[str, Any]) -> None:
        chunk_id = str(citation["chunk_id"])
        if chunk_id not in self._seen:
            self._seen.add(chunk_id)
            self.items.append(citation)


async def _filenames(user_id: str, document_ids: list[str]) -> dict[str, str]:
    if not document_ids:
        return {}
    async with pool.connection() as conn:
        rows = await (await conn.execute(
            """
            SELECT id, filename
            FROM documents
            WHERE user_id = %s AND id = ANY(%s::uuid[]) AND deleted_at IS NULL
            """,
            (user_id, document_ids),
        )).fetchall()
    return {str(row[0]): row[1] for row in rows}


def create_rag_tool(
    *,
    principal: Principal,
    citation_collector: CitationCollector,
    session_id: str | None = None,
):
    """Create a request-local tool whose identity cannot be model-controlled."""

    @tool(args_schema=PersonalKnowledgeSearchInput)
    async def search_personal_knowledge(query: str, top_k: int = 5) -> dict[str, Any]:
        """搜索当前用户的个人文档。仅在回答需要文档依据时调用。"""
        try:
            result = await knowledge_service.search(
                query,
                principal=principal,
                top_k=min(max(top_k, 1), 5),
                session_id=session_id,
            )
            filename_map = await _filenames(
                principal.user_id,
                list({chunk.document_id for chunk in result.chunks}),
            )
            for chunk in result.chunks:
                citation_collector.add({
                    "chunk_id": chunk.chunk_id,
                    "document_id": chunk.document_id,
                    "source": filename_map.get(chunk.document_id, "未知文件"),
                    "content": chunk.content[:600],
                    "page_start": chunk.page_start,
                    "page_end": chunk.page_end,
                    "score": round(chunk.score, 4),
                })
            return {
                "context": [
                    {
                        "filename": filename_map.get(chunk.document_id, "未知文件"),
                        "page": chunk.page_start,
                        "content": chunk.content[:600],
                    }
                    for chunk in result.chunks
                ],
                "total": result.total,
            }
        except Exception as exc:
            logger.exception("personal knowledge tool failed")
            return {"context": [], "total": 0, "error": str(exc)[:200]}

    return search_personal_knowledge
