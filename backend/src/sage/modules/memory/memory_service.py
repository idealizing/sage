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
from dataclasses import dataclass
from typing import Any, List, Optional
from uuid import uuid4

from langchain_openai import ChatOpenAI

from sage.core.settings import settings
from sage.modules.knowledge.services.audit_log_service import audit_log_service
from sage.modules.knowledge.services.principal import Principal
from sage.modules.memory.schemas import MemoryValue
from sage.modules.memory.store import get_store


@dataclass
class MemoryRecord:
    key: str
    content: str
    type: str
    confidence: float
    created_at: str
    score: Optional[float] = None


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
        store = get_store()
        ns = self._ns(principal)
        await store.adelete(ns, key)
        await self._audit.log_event(
            action="memory.delete",
            resource_type="memory",
            user_id=principal.user_id,
            resource_id=key,
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )

    # ----- helper -----

    @staticmethod
    def _to_record(item) -> MemoryRecord:
        value = item.value or {}
        created_at = value.get("created_at", "")
        if created_at and len(created_at) >= 19:
            created_at = created_at[:19]
        return MemoryRecord(
            key=item.key,
            content=value.get("content", ""),
            type=value.get("type", "fact"),
            confidence=float(value.get("confidence", 0.8)),
            created_at=created_at,
            score=getattr(item, "score", None),
        )


# Module-level singleton
memory_service = MemoryService()
