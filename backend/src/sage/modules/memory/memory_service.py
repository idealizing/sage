"""Canonical MemoryService — single source of truth for memory reads & writes.

The memory layer has historically lived inside ``memory/tools.py`` as LangChain
tool factories. With the platform transformation, memory must be reachable
from MCP and from any future caller, not just the chat agent. This service is
the only place that calls :func:`get_store` directly — every transport layer
(chat tool, MCP tool, future REST API) calls the service.

Namespace invariant
-------------------
``("memories", "user", principal.user_id)``.

For an agent API key, ``principal.user_id`` is the *bound* user — the memory
namespace is per-user, NOT per-agent. Two agents bound to the same user see
the same memory; an agent bound to user A cannot see user B's memory.

Audit
-----
Every read/write/delete writes a row to ``audit_events`` with
``resource_type='memory'`` and the standard provenance columns
(``agent_id``, ``principal_type``, ``source``).
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, List, Optional
from uuid import uuid4

from langchain_openai import ChatOpenAI

from sage.core.database import pool
from sage.core.settings import settings
from sage.modules.knowledge.services.audit_log_service import audit_log_service
from sage.modules.knowledge.services.principal import Principal
from sage.modules.memory.schemas import MemoryValue
from sage.modules.memory.store import get_store

logger = logging.getLogger(__name__)


@dataclass
class MemoryRecord:
    key: str
    content: str
    type: str
    confidence: float
    created_at: str
    score: Optional[float] = None
    # Extended fields populated by ``_to_record``. Optional with defaults so
    # legacy MCP/chat callers that only read core fields keep working.
    keyword: str = ""
    source_session: Optional[str] = None
    source: Optional[str] = None  # derived from value.metadata.source (chat/mcp/web)
    entities: List[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    updated_at: str = ""


# -----------------------------------------------------------------------------
# Keyword extraction — moved here from memory/tools.py so chat and MCP share it.
# -----------------------------------------------------------------------------

async def _extract_keyword_with_llm(content: str, memory_type: str) -> str:
    """Use a fast LLM to extract a short keyword label for the memory."""
    if not content:
        return ""
    try:
        llm = ChatOpenAI(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            model="deepseek-chat",
            temperature=0,
            max_tokens=20,
        )
        prompt = (
            f"从以下记忆内容中提取一个简短的关键词标签（最多 6 个字）。\n"
            f"要求：\n1. 只返回关键词，不要解释\n2. 不要包含通用词\n\n"
            f"类型: {memory_type}\n内容: {content}\n关键词:"
        )
        response = await llm.ainvoke(prompt)
        keyword = (response.content or "").strip()
        for prefix in ("关键词：", "关键词:"):
            if keyword.startswith(prefix):
                keyword = keyword[len(prefix):]
        if len(keyword) > 8:
            keyword = keyword[:8]
        return keyword
    except Exception:
        return _extract_keyword_simple(content, memory_type)


def _extract_keyword_simple(content: str, memory_type: str) -> str:
    """Rule-based fallback when the LLM is unavailable."""
    keywords = {
        "Python": "Python", "VS Code": "VS Code", "IDE": "IDE",
        "爬山": "爬山", "科幻": "科幻", "深度学习": "深度学习",
        "AI": "AI", "Agent": "Agent", "阅读": "阅读", "编程": "编程",
        "软件工程师": "软件工程师", "工程师": "工程师",
    }
    for kw in keywords:
        if kw in content:
            return keywords[kw]
    text = content
    for prefix in ("用户是", "用户是一名", "用户喜欢", "用户偏好", "用户正在", "用户希望"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    return text[:6] if len(text) > 6 else text


# -----------------------------------------------------------------------------
# MemoryService
# -----------------------------------------------------------------------------

class MemoryService:
    """Canonical memory reads & writes. Used by chat (per-user) and MCP (per-agent)."""

    def __init__(self) -> None:
        self._audit = audit_log_service

    @staticmethod
    def _ns(principal: Principal) -> tuple:
        """Per-user namespace. Agent-bound calls use the bound user_id."""
        return ("memories", "user", principal.user_id)

    async def search(
        self, query: str, *, principal: Principal, limit: int = 5
    ) -> List[MemoryRecord]:
        store = get_store()
        ns = self._ns(principal)
        items = await store.asearch(ns, query=query, limit=limit)
        records = [self._to_record(item) for item in items]
        await self._audit.log_event(
            action="memory.read",
            resource_type="memory",
            user_id=principal.user_id,
            resource_id=None,
            details={"query": query, "limit": limit, "result_count": len(records)},
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )
        return records

    async def save(
        self,
        content: str,
        *,
        principal: Principal,
        memory_type: str = "fact",
        confidence: float = 0.8,
        source_session: Optional[str] = None,
        entities: Optional[List[str]] = None,
        metadata: Optional[dict] = None,
    ) -> str:
        store = get_store()
        ns = self._ns(principal)
        key = str(uuid4())
        keyword = await _extract_keyword_with_llm(content, memory_type)
        memory = MemoryValue(
            type=memory_type,
            content=content,
            keyword=keyword,
            confidence=confidence,
            source_session=source_session,
            entities=entities or [],
            metadata=metadata or {},
        )
        await store.aput(ns, key, memory.model_dump())

        await self._audit.log_event(
            action="memory.write",
            resource_type="memory",
            user_id=principal.user_id,
            resource_id=key,
            details={
                "type": memory_type,
                "content_length": len(content),
                "confidence": confidence,
                "keyword": keyword,
            },
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )
        return key

    async def list(
        self, *, principal: Principal, memory_type: Optional[str] = None, limit: int = 100
    ) -> List[MemoryRecord]:
        store = get_store()
        ns = self._ns(principal)
        items = await store.asearch(ns, limit=limit)
        if memory_type:
            items = [it for it in items if (it.value or {}).get("type") == memory_type]
        records = [self._to_record(item) for item in items]
        await self._audit.log_event(
            action="memory.list",
            resource_type="memory",
            user_id=principal.user_id,
            details={
                "filter_type": memory_type,
                "limit": limit,
                "result_count": len(records),
            },
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )
        return records

    async def delete(self, key: str, *, principal: Principal) -> None:
        """Delete a memory by key and clean its vector row.

        ``store.adelete`` only removes the kv row from ``memories``. The
        vector lives in a sibling ``store_vectors`` table — leaving it
        orphaned breaks similarity search down the line (the vector still
        comes back from cosine queries with no matching kv to read). We
        clean it in the same logical operation, using the shared pool
        rather than opening a side-channel connection (which is what the
        legacy ``api.py:_delete_vector`` did).
        """
        store = get_store()
        ns = self._ns(principal)
        await store.adelete(ns, key)
        try:
            async with pool.connection() as conn:
                await conn.execute(
                    "DELETE FROM store_vectors WHERE key = %s",
                    (key,)
                )
        except Exception:
            # ``store_vectors`` is only created when embedding indexing is
            # configured (see ``init_store``). Vector cleanup is best-effort
            # — the kv row is already gone, which is the authoritative state.
            pass
        await self._audit.log_event(
            action="memory.delete",
            resource_type="memory",
            user_id=principal.user_id,
            resource_id=key,
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )

    # ----- Management API surface (new in stage11+) -----

    async def get(self, key: str, *, principal: Principal) -> Optional[MemoryRecord]:
        """Fetch a single memory by key, scoped to the principal's namespace.

        Returns ``None`` when the key is absent — the caller decides whether
        to raise 404. No audit row: bulk list + drawer-open patterns would
        otherwise flood ``audit_events``.
        """
        store = get_store()
        ns = self._ns(principal)
        item = await store.aget(ns, key)
        if item is None:
            return None
        return self._to_record(item)

    async def update(
        self,
        key: str,
        *,
        principal: Principal,
        content: Optional[str] = None,
        confidence: Optional[float] = None,
        entities: Optional[List[str]] = None,
        metadata: Optional[dict] = None,
    ) -> Optional[MemoryRecord]:
        """Partial update; only non-None fields are applied.

        Re-extracts ``keyword`` when ``content`` changes, refreshes
        ``updated_at``, and writes back via ``store.aput`` so langgraph's
        index_config (``fields=["content"]``) re-embeds on the next
        write. Returns the updated record, or None if the key is gone.
        """
        store = get_store()
        ns = self._ns(principal)
        item = await store.aget(ns, key)
        if item is None:
            return None
        value = dict(item.value or {})
        changed_fields: List[str] = []
        if content is not None and content != value.get("content"):
            value["content"] = content
            value["keyword"] = await _extract_keyword_with_llm(
                content, value.get("type", "fact")
            )
            changed_fields.append("content")
        if confidence is not None and confidence != value.get("confidence"):
            value["confidence"] = confidence
            changed_fields.append("confidence")
        if entities is not None and entities != value.get("entities"):
            value["entities"] = entities
            changed_fields.append("entities")
        if metadata is not None and metadata != value.get("metadata"):
            value["metadata"] = metadata
            changed_fields.append("metadata")
        if not changed_fields:
            return self._to_record(item)
        value["updated_at"] = datetime.now().isoformat()
        await store.aput(ns, key, value)
        await self._audit.log_event(
            action="memory.update",
            resource_type="memory",
            user_id=principal.user_id,
            resource_id=key,
            details={"fields": changed_fields},
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )
        # Re-fetch so the returned record reflects the actual stored shape.
        updated = await store.aget(ns, key)
        return self._to_record(updated) if updated else None

    async def list_paginated(
        self,
        *,
        principal: Principal,
        query: Optional[str] = None,
        memory_type: Optional[str] = None,
        source: Optional[str] = None,
        min_confidence: Optional[float] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[List[MemoryRecord], int]:
        """List memories with management filters and pagination.

        - ``query`` triggers similarity ranking via ``store.asearch(ns, query=...)``;
          omitting it returns the most-recent set (limit-based scan).
        - ``memory_type`` / ``source`` / ``min_confidence`` filter post-scan
          because LangChain's store layer doesn't expose JSONB predicates
          directly. ``source`` is read from ``value.metadata.source`` (chat /
          mcp / web), which is populated by the audit-bearing write paths.
        - Returns ``(records, total)``: ``total`` is the count AFTER filters
          but BEFORE pagination so the UI can render correct page counts.

        Pagination cap: ``page_size`` is bounded by the caller (FastAPI
        Query). To compute totals without a separate query, we pull up to
        ``max(page * page_size, MAX_SCAN)`` items and slice client-side.
        That's acceptable while per-user memory counts stay small — when
        they don't, swap to a dedicated SQL count.
        """
        store = get_store()
        ns = self._ns(principal)
        # Pull enough items to cover the requested page. 1000 is the same
        # ceiling the visualization endpoints use; in practice users have
        # far fewer memories.
        scan_limit = max(page * page_size, 200)
        scan_limit = min(scan_limit, 1000)
        if query:
            items = await store.asearch(ns, query=query, limit=scan_limit)
        else:
            items = await store.asearch(ns, limit=scan_limit)

        def _passes(item) -> bool:
            v = item.value or {}
            if memory_type and v.get("type") != memory_type:
                return False
            if min_confidence is not None and float(v.get("confidence", 0.0)) < min_confidence:
                return False
            if source:
                src = (v.get("metadata") or {}).get("source")
                if src != source:
                    return False
            return True

        filtered = [it for it in items if _passes(it)]
        total = len(filtered)
        start = (page - 1) * page_size
        page_items = filtered[start:start + page_size]
        records = [self._to_record(it) for it in page_items]

        await self._audit.log_event(
            action="memory.list",
            resource_type="memory",
            user_id=principal.user_id,
            details={
                "filter_query": bool(query),
                "filter_type": memory_type,
                "filter_source": source,
                "filter_min_confidence": min_confidence,
                "page": page,
                "page_size": page_size,
                "result_count": len(records),
                "total": total,
            },
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )
        return records, total

    async def stats(self, *, principal: Principal) -> dict:
        """Aggregate per-type and per-source counts for the management UI.

        Returns ``{total, types, sources, oldest, newest}``. The source
        breakdown bucket-defaults missing values to ``'unknown'`` so chat
        memories written before the source field existed still appear.
        """
        store = get_store()
        ns = self._ns(principal)
        items = await store.asearch(ns, limit=1000)

        types: dict[str, int] = {}
        sources: dict[str, int] = {}
        oldest: Optional[str] = None
        newest: Optional[str] = None
        for it in items:
            v = it.value or {}
            t = v.get("type", "unknown")
            types[t] = types.get(t, 0) + 1
            src = (v.get("metadata") or {}).get("source") or "unknown"
            sources[src] = sources.get(src, 0) + 1
            ts = v.get("created_at")
            if ts:
                oldest = ts if oldest is None else min(oldest, ts)
                newest = ts if newest is None else max(newest, ts)
        return {
            "total": len(items),
            "types": types,
            "sources": sources,
            "oldest": oldest,
            "newest": newest,
        }

    # ----- helper -----

    @staticmethod
    def _to_record(item) -> MemoryRecord:
        value = item.value or {}
        created_at = value.get("created_at", "")
        if created_at and len(created_at) >= 19:
            created_at = created_at[:19]
        updated_at = value.get("updated_at", "") or created_at
        if updated_at and len(updated_at) >= 19:
            updated_at = updated_at[:19]
        metadata = value.get("metadata") or {}
        return MemoryRecord(
            key=item.key,
            content=value.get("content", ""),
            type=value.get("type", "fact"),
            confidence=float(value.get("confidence", 0.8)),
            created_at=created_at,
            score=getattr(item, "score", None),
            keyword=value.get("keyword", "") or "",
            source_session=value.get("source_session"),
            source=metadata.get("source"),
            entities=list(value.get("entities") or []),
            metadata=metadata,
            updated_at=updated_at,
        )


# Module-level singleton
memory_service = MemoryService()
