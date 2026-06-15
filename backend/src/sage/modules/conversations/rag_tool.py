"""search_knowledge_base Agent Tool.

Design contract:
1. **Server-side permission boundary**: ``allowed_kb_ids`` is captured in a
   closure. The tool's Pydantic schema has NO ``knowledge_base_ids`` field —
   the model cannot inject KBs that the principal is not authorized to access.
2. **Dual output**:
   - Return value to the LLM: trimmed text context (≤600 chars per chunk).
   - CitationCollector side-effect: full citation metadata for the SSE
     ``citations`` event after the agent stream ends.
3. **Soft failure**: any error (DB unavailable, hybrid_retrieval raise, ...)
   returns ``{"error": "..."}`` so the Agent can degrade gracefully instead of
   the tool_call bubbling up and aborting the run.
4. **Length caps**: top_k ≤ 5, per-chunk text ≤ 600 chars. Prevents the LLM
   context window from blowing up on verbose tool results.

Sprint 1 refactor: the body is now a thin wrapper over :class:`KnowledgeService`.
The contract (schema, length caps, soft-fail, citation side-effect) is
preserved. The Principal is captured in the closure so every call is
auditable with the correct agent_id / source.
"""
from typing import Any, Dict, List
import logging

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from sage.core.database import pool
from sage.modules.knowledge.services.knowledge_service import knowledge_service
from sage.modules.knowledge.services.principal import Principal

logger = logging.getLogger(__name__)


class RagSearchInput(BaseModel):
    """Args the Agent is allowed to pass. Note: no kb_ids."""

    query: str = Field(..., min_length=1, max_length=1000,
                       description="The retrieval question, in the user's language")
    top_k: int = Field(5, ge=1, le=10,
                       description="Number of chunks to return (1-10, default 5)")


class CitationCollector:
    """Per-request deduped citation store. Read once after agent stream ends."""

    def __init__(self) -> None:
        self._seen: set[str] = set()
        self.items: List[Dict[str, Any]] = []

    def add(
        self,
        *,
        chunk_id: str,
        document_id: str,
        knowledge_base_id: str,
        filename: str,
        content: str,
        page_start: int,
        page_end: int,
        score: float,
    ) -> None:
        if chunk_id in self._seen:
            return
        self._seen.add(chunk_id)
        self.items.append(
            {
                "chunk_id": chunk_id,
                "document_id": document_id,
                "knowledge_base_id": knowledge_base_id,
                "source": filename,
                "content": content,
                "page_start": page_start,
                "page_end": page_end,
                "score": round(score, 4),
            }
        )


async def _bulk_filenames(doc_ids: List[str]) -> Dict[str, str]:
    """Resolve document_id → filename with a single query (avoid N+1)."""
    if not doc_ids:
        return {}
    async with pool.connection() as conn:
        r = await conn.execute(
            "SELECT id, filename FROM documents WHERE id = ANY(%s::uuid[])",
            (doc_ids,),
        )
        return {str(row[0]): (row[1] or "未知文件") for row in await r.fetchall()}


def create_rag_tool(
    *,
    principal: Principal,
    workspace_id: str,
    allowed_kb_ids: List[str],
    citation_collector: CitationCollector,
):
    """Build a search_knowledge_base tool with bound permissions.

    Lifecycle: ONE call per request. Do not share across requests.

    ``allowed_kb_ids`` is the pre-resolved scope (set by the chat endpoint
    via ``permission_service.resolve_kb_scope(principal, workspace_id, requested)``).
    The closure freezes it so the tool cannot widen scope at runtime.

    Returns a langchain BaseTool.
    """
    if not allowed_kb_ids:
        @tool(args_schema=RagSearchInput)
        async def search_knowledge_base(query: str, top_k: int = 5) -> Dict[str, Any]:
            """无可用知识库。请直接回答用户问题,不要编造内部信息。"""
            return {"context": [], "total": 0, "reason": "no accessible KB"}

        return search_knowledge_base

    kb_ids_snapshot = list(allowed_kb_ids)  # defensive copy

    @tool(args_schema=RagSearchInput)
    async def search_knowledge_base(query: str, top_k: int = 5) -> Dict[str, Any]:
        """搜索企业内部知识库。

        何时调用:
          - 用户提到"这个产品""文档""手册""制度""内部资料""项目背景"等
          - 需要引用具体来源 / 想要依据知识库回答

        何时**不**调用:
          - 通用知识(科学/历史/常识/翻译)
          - 闲聊/问候/创作/纯代码生成
          - 模型自身知识足以回答的问题

        返回:最多 top_k 个最相关片段(含文件名/页码/内容)。
        """
        try:
            capped_top_k = min(max(1, top_k), 5)
            result = await knowledge_service.search(
                query,
                principal=principal,
                workspace_id=workspace_id,
                knowledge_base_ids=kb_ids_snapshot,
                top_k=capped_top_k,
            )
            chunks = result.chunks

            # Pre-resolve filenames (one query, avoid N+1)
            doc_ids = list({c.document_id for c in chunks})
            filename_map = await _bulk_filenames(doc_ids)

            # Side-effect: push full citations to the per-request collector
            for c in chunks:
                citation_collector.add(
                    chunk_id=c.chunk_id,
                    document_id=c.document_id,
                    knowledge_base_id=c.knowledge_base_id,
                    filename=filename_map.get(c.document_id, "未知文件"),
                    content=c.content[:600],
                    page_start=c.page_start,
                    page_end=c.page_end,
                    score=c.score,
                )

            # Return trimmed context to the LLM
            context = [
                {
                    "filename": filename_map.get(c.document_id, "未知文件"),
                    "page": f"第 {c.page_start} 页" if c.page_start else "",
                    "content": c.content[:600],
                }
                for c in chunks
            ]
            return {"context": context, "total": result.total}

        except Exception as e:
            # Tool errors should not crash the agent run — return error dict.
            logger.exception("RAG tool error: %s", e)
            return {"context": [], "total": 0, "error": str(e)[:200]}

    return search_knowledge_base
