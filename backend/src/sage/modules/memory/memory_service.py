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
from datetime import datetime, timezone
from typing import Any, List, Literal, Optional
from uuid import uuid4

from langchain_openai import ChatOpenAI

from sage.core.database import pool
from sage.core.settings import settings
from sage.modules.knowledge.services.audit_log_service import audit_log_service
from sage.modules.knowledge.services.principal import Principal
from sage.modules.memory._time import in_days_to_iso, parse_iso_utc, utc_now_iso
from sage.modules.memory.forget_engine import evaluate_forget_reason, is_active
from sage.modules.memory.schemas import MemoryValue
from sage.modules.memory.store import get_store

logger = logging.getLogger(__name__)


@dataclass
class MemoryRecord:
    """Service 层返回的记忆记录。

    与 ``MemoryValue`` 不同:Record 是面向调用方的扁平形状,
    metadata.source 已被提取到顶层 ``source``,所有时间戳裁剪到秒。
    生命周期字段(rc.2 新增)对前端/审计抽屉可见。
    """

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
    # rc.2 生命周期字段(向后兼容默认值,老调用方可忽略)
    lifecycle: str = "active"
    forget_policy: Optional[dict] = None  # 序列化后的 dict;前端按 kind 分支渲染
    forgotten_at: Optional[str] = None
    forgotten_reason: Optional[str] = None
    superseded_by: Optional[str] = None
    is_pinned: bool = False
    revived_at: Optional[str] = None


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
        """语义/关键词检索,只返回 active 记忆。

        实现要点(见 plans/misty-mapping-star.md 三条 invariant):
        - **渐进 over-fetch**:lazy-only 检测意味着未触达的过期记忆仍有 vector
          行,asearch 的 top-K 可能混入候选。第一次拉 ``min(limit*2, MAX_SCAN)``
          兜底,不够就翻倍直到 MAX_SCAN=200。**起步必须 ≤ MAX_SCAN**,否则
          ``limit ≥ MAX_SCAN/2`` 的调用第一轮 fetch 就超 cap,while 条件直接
          False 跳过,函数返回空(review 发现的 silent regression)。
        - **is_active 兜底过滤**:invariant #1 防 forgotten 漏出;并对每个
          non-active 候选触发 ``_ensure_no_orphan_vector`` 自愈(transition
          时若 vector 删除失败,这里补救)。
        - **命中 evaluate_forget_reason 立即 transition**:并从结果集剔除。
        """
        ns = self._ns(principal)
        now = datetime.now(timezone.utc)
        MAX_SCAN = 200
        # 起步上限是 MAX_SCAN —— 大 limit 调用也保证至少跑一轮。
        fetch = max(min(limit * 2, MAX_SCAN), 1)
        seen: set[str] = set()
        active_records: List[MemoryRecord] = []
        store = get_store()

        while len(active_records) < limit:
            items = await store.asearch(ns, query=query, limit=fetch)
            for item in items:
                if item.key in seen:
                    continue
                seen.add(item.key)
                value = item.value or {}
                if not is_active(value):
                    await self._ensure_no_orphan_vector(ns, item.key, value)
                    continue
                reason = evaluate_forget_reason(value, now)
                if reason:
                    await self._transition_to_forgotten(
                        ns, item.key, value, reason, principal
                    )
                    continue
                active_records.append(self._to_record(item))
                if len(active_records) >= limit:
                    break
            if len(active_records) >= limit:
                break
            if len(items) < fetch:
                break  # store 已无更多结果
            if fetch >= MAX_SCAN:
                break  # 已到上限,不再扩展
            fetch = min(fetch * 2, MAX_SCAN)

        await self._audit.log_event(
            action="memory.read",
            resource_type="memory",
            user_id=principal.user_id,
            resource_id=None,
            details={
                "query": query,
                "limit": limit,
                "result_count": len(active_records),
            },
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )
        return active_records[:limit]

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
        forget_policy: Optional[dict] = None,
        is_pinned: bool = False,
    ) -> str:
        """保存一条记忆。

        ``forget_policy`` 接受**已序列化的 dict**(由调用方/REST 层从
        ForgetPolicyTTL/ForgetPolicyGoal 实例 ``model_dump()`` 得到),
        而不是 pydantic 实例 —— 这样 service 层不需要在 imports 里耦合
        具体的 policy 类。schema invariant 由 MemoryValue 的 model_validator
        统一校验(type='goal' 必须配 ForgetPolicyGoal 等)。
        """
        store = get_store()
        ns = self._ns(principal)
        key = str(uuid4())
        keyword = await _extract_keyword_with_llm(content, memory_type)
        # 通过 MemoryValue 构造,自动跑 model_validator;type/policy 不一致会抛
        memory = MemoryValue(
            type=memory_type,  # type: ignore[arg-type]
            content=content,
            keyword=keyword,
            confidence=confidence,
            source_session=source_session,
            entities=entities or [],
            metadata=metadata or {},
            forget_policy=forget_policy,  # type: ignore[arg-type]
            is_pinned=is_pinned,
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
                "has_forget_policy": forget_policy is not None,
                "policy_kind": (forget_policy or {}).get("kind"),
                "is_pinned": is_pinned,
            },
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )
        return key

    async def list(
        self, *, principal: Principal, memory_type: Optional[str] = None, limit: int = 100
    ) -> List[MemoryRecord]:
        """列出 active 记忆(不分页)。chat tool ``list_memories`` 用这个。

        与 search 共享同一套 lifecycle 过滤逻辑:is_active 兜底 + lazy
        transition + orphan 重清。``memory_type`` 过滤在 lifecycle 之后。
        不像 search 那样做渐进 over-fetch —— 这里 limit=100 默认足够,
        且 chat tool 调用方期望"列出全部",而不是"top-K"。
        """
        store = get_store()
        ns = self._ns(principal)
        now = datetime.now(timezone.utc)
        items = await store.asearch(ns, limit=limit)

        active_records: List[MemoryRecord] = []
        for item in items:
            value = item.value or {}
            if not is_active(value):
                await self._ensure_no_orphan_vector(ns, item.key, value)
                continue
            reason = evaluate_forget_reason(value, now)
            if reason:
                await self._transition_to_forgotten(
                    ns, item.key, value, reason, principal
                )
                continue
            if memory_type and value.get("type") != memory_type:
                continue
            active_records.append(self._to_record(item))

        await self._audit.log_event(
            action="memory.list",
            resource_type="memory",
            user_id=principal.user_id,
            details={
                "filter_type": memory_type,
                "limit": limit,
                "result_count": len(active_records),
            },
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )
        return active_records

    async def delete(self, key: str, *, principal: Principal) -> None:
        """硬删除一条记忆 —— 不可恢复,与 forget(软标可 revive)语义不同。

        使用场景:用户明确要"永久删除"(GDPR/隐私请求),或开发者清理脏数据。
        其他想"忘记"的场景应该用 ``forget`` 或 ``mark_goal_completed``。

        ``store.adelete`` 只删 ``store`` 表的 kv 行;``store_vectors``
        是兄弟表,必须显式清理(否则相似度查询会拿到孤儿向量,但 kv 已没)。
        走 ``_delete_vector`` helper(带 prefix 严格约束),与 forget
        路径共享同一份 SQL。
        """
        store = get_store()
        ns = self._ns(principal)
        await store.adelete(ns, key)
        await self._delete_vector(ns, key)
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
        """**DEPRECATED** —— 请改用 ``get_active()`` / ``get_detail()`` / ``get_raw()``。

        rc.2 收口:历史上 ``get()`` 不做 lifecycle 检查,会泄漏 forgotten
        记忆 + 不触发 lazy transition。所有外部调用方已迁移完毕(REST 走
        ``get_active``,详情抽屉走 ``get_detail(include_forgotten=True)``,
        内部写路径走 ``get_raw``)。

        留这个 wrapper 是兜底:任何遗漏调用都被悄悄路由到 ``get_active``,
        保证不漏 forgotten + 触发 lazy transition,同时 logger.warning 让
        开发期能发现意外调用。下一个发布周期可以彻底删除。
        """
        logger.warning(
            "MemoryService.get() is deprecated; use get_active/get_detail/get_raw"
        )
        return await self.get_active(key, principal=principal)

    async def update(
        self,
        key: str,
        *,
        principal: Principal,
        content: Optional[str] = None,
        confidence: Optional[float] = None,
        entities: Optional[List[str]] = None,
        metadata: Optional[dict] = None,
        forget_policy: Optional[dict] = None,
        is_pinned: Optional[bool] = None,
    ) -> Optional[MemoryRecord]:
        """Partial update; only non-None fields are applied.

        Re-extracts ``keyword`` when ``content`` changes, refreshes
        ``updated_at``, and writes back. Returns the updated record, or None
        if the key is gone.

        rc.2 写策略:
        - **content 变化**:走 ``_put_with_index`` 触发 langgraph re-embed
          (``fields=["content"]``);新 vector 行写入。
        - **仅元数据变化**(forget_policy / is_pinned / confidence / entities /
          metadata):走 ``_put_metadata_only``,不 re-embed,不依赖 embedding
          服务 —— 把改 TTL / pin 这种轻量编辑解耦于外部依赖。

        rc.2 防御:**拒绝更新 forgotten 记忆** —— 否则 aput 会重建
        _transition_to_forgotten 刚硬删的 store_vectors 行,违反 invariant #1。
        要修改一条 forgotten 记忆的内容,先 ``revive`` 再 ``update``。
        生命周期切换(forgotten → active 或反向)不通过 update 走,而是
        显式调 ``revive`` / ``forget`` —— 防止 update 路径成为状态机后门。
        """
        # forget_policy 校验:Pydantic 的 ForgetPolicy 接受时已校验格式;
        # 这里把 dict 通过 schema 验证一遍以拒绝不合法 kind / TTL 过期等。
        # 注意:输入边界(MemoryUpdateRequest)已经验过 future,这是兜底。
        if forget_policy is not None:
            from sage.modules.memory.schemas import ForgetPolicyGoal, ForgetPolicyTTL
            kind = forget_policy.get("kind")
            if kind == "ttl":
                ForgetPolicyTTL.model_validate(forget_policy)
            elif kind == "goal":
                ForgetPolicyGoal.model_validate(forget_policy)
            else:
                raise ValueError(f"unsupported forget_policy kind: {kind!r}")

        store = get_store()
        ns = self._ns(principal)
        item = await store.aget(ns, key)
        if item is None:
            return None
        value = dict(item.value or {})
        if not is_active(value):
            raise ValueError(
                "cannot update a forgotten memory; revive it first"
            )
        changed_fields: List[str] = []
        content_changed = False
        if content is not None and content != value.get("content"):
            value["content"] = content
            value["keyword"] = await _extract_keyword_with_llm(
                content, value.get("type", "fact")
            )
            changed_fields.append("content")
            content_changed = True
        if confidence is not None and confidence != value.get("confidence"):
            value["confidence"] = confidence
            changed_fields.append("confidence")
        if entities is not None and entities != value.get("entities"):
            value["entities"] = entities
            changed_fields.append("entities")
        if metadata is not None and metadata != value.get("metadata"):
            value["metadata"] = metadata
            changed_fields.append("metadata")
        if forget_policy is not None and forget_policy != value.get("forget_policy"):
            value["forget_policy"] = forget_policy
            changed_fields.append("forget_policy")
        if is_pinned is not None and is_pinned != value.get("is_pinned"):
            value["is_pinned"] = is_pinned
            changed_fields.append("is_pinned")
        if not changed_fields:
            return self._to_record(item)

        # MemoryValue model_validator 在这里跑 —— type='goal' ↔ ForgetPolicyGoal
        # 等 invariant 在 update 路径上也强制
        value["updated_at"] = utc_now_iso()
        MemoryValue.model_validate(value)

        # 只改元数据时跳 re-embed(invariant #2 兼容,且省一次 LLM 调用)
        if content_changed:
            await self._put_with_index(ns, key, value)
        else:
            await self._put_metadata_only(ns, key, value)

        await self._audit.log_event(
            action="memory.update",
            resource_type="memory",
            user_id=principal.user_id,
            resource_id=key,
            details={"fields": changed_fields, "re_embedded": content_changed},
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
        lifecycle: Literal["active", "forgotten", "all"] = "active",
    ) -> tuple[List[MemoryRecord], int]:
        """REST 管理面板用的分页列表,支持 lifecycle 维度。

        关键语义:
        - ``lifecycle='active'`` 默认行为:与 list 等价的过滤 + lazy
          transition;``query`` 走 vector 语义检索。
        - ``lifecycle='forgotten' or 'all'``:**语义搜索退化** —— forgotten
          记忆的 vector 已硬删,vector 检索物理上无法命中;所以这两种模式
          下 ``query`` 退化为 KV 全扫 + ``content`` 子串匹配(不区分大小写)。
          REST 层 + 前端会显示提示。
        - ``page_size`` / ``page`` 在过滤后切片;``total`` 反映过滤后(切片前)
          数量,UI 据此计算总页数。

        ``MAX_SCAN=1000`` 是单次拉取上限;超过此尾巴的记忆不会被 stats /
        list_paginated 触达 —— lazy-only 模型的已知妥协(见 plan)。
        """
        store = get_store()
        ns = self._ns(principal)
        now = datetime.now(timezone.utc)

        # 拉取量:覆盖到当前页,且不超过 1000
        scan_limit = max(page * page_size, 200)
        scan_limit = min(scan_limit, 1000)

        # 语义搜索仅在 active 模式下生效;其他模式 query 退化为子串匹配
        use_semantic = bool(query) and lifecycle == "active"
        if use_semantic:
            items = await store.asearch(ns, query=query, limit=scan_limit)
        else:
            items = await store.asearch(ns, limit=scan_limit)

        # 第一遍:lifecycle 过滤 + lazy transition + orphan 重清
        surviving: list = []
        for item in items:
            value = item.value or {}
            item_active = is_active(value)
            if item_active:
                reason = evaluate_forget_reason(value, now)
                if reason:
                    await self._transition_to_forgotten(
                        ns, item.key, value, reason, principal
                    )
                    if lifecycle == "active":
                        continue
                    # 重读 transition 后的 forgotten 状态
                    fresh = await store.aget(ns, item.key)
                    if fresh is not None:
                        surviving.append(fresh)
                else:
                    if lifecycle == "forgotten":
                        continue
                    surviving.append(item)
            else:
                # 已 forgotten —— 重清孤儿 vector(invariant #1 自愈)
                await self._ensure_no_orphan_vector(ns, item.key, value)
                if lifecycle == "active":
                    continue
                surviving.append(item)

        # 第二遍:type / source / confidence / 子串 query 过滤
        def _passes(it) -> bool:
            v = it.value or {}
            if memory_type and v.get("type") != memory_type:
                return False
            if min_confidence is not None and float(v.get("confidence", 0.0)) < min_confidence:
                return False
            if source:
                src = (v.get("metadata") or {}).get("source")
                if src != source:
                    return False
            # query 的退化匹配:lifecycle != 'active' 时已经走这里
            if query and not use_semantic:
                content = v.get("content", "") or ""
                if query.lower() not in content.lower():
                    return False
            return True

        filtered = [it for it in surviving if _passes(it)]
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
                "filter_query_mode": "semantic" if use_semantic else ("substring" if query else None),
                "filter_type": memory_type,
                "filter_source": source,
                "filter_min_confidence": min_confidence,
                "filter_lifecycle": lifecycle,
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
        """记忆面板的聚合统计。

        返回字段:
        - ``total``:全量(active + forgotten)
        - ``active_total`` / ``forgotten_total`` / ``pinned_count``:细分
        - ``types`` / ``sources``:**仅统计 active 记忆**(forgotten 不应
          污染业务面板的类型/来源分布)
        - ``oldest`` / ``newest``:active 记忆的 created_at 时间范围

        副作用:扫描全量(limit=1000)时对每条 active 记忆触发 lazy
        transition,对 forgotten 记忆触发 orphan vector 重清。这是
        lazy-only 模型清理"未触达过期记忆"的主要路径之一。
        """
        store = get_store()
        ns = self._ns(principal)
        now = datetime.now(timezone.utc)
        items = await store.asearch(ns, limit=1000)

        active_total = 0
        forgotten_total = 0
        pinned_count = 0
        types: dict[str, int] = {}
        sources: dict[str, int] = {}
        oldest: Optional[str] = None
        newest: Optional[str] = None
        # 平行的 datetime 镜像,用于真正的时间比较 —— 避免 string min/max
        # 在混合 tz 格式(naive 与 aware)下错乱:'+' (0x2B) < '0' (0x30)
        # 会让带 +00:00 后缀的字符串在 string min 中错排。
        oldest_dt: Optional[datetime] = None
        newest_dt: Optional[datetime] = None

        for item in items:
            value = item.value or {}
            if not is_active(value):
                # 已 forgotten —— 顺手重清孤儿 vector
                await self._ensure_no_orphan_vector(ns, item.key, value)
                forgotten_total += 1
                continue

            reason = evaluate_forget_reason(value, now)
            if reason:
                await self._transition_to_forgotten(
                    ns, item.key, value, reason, principal
                )
                forgotten_total += 1
                continue

            # 此刻 item 仍是 active
            active_total += 1
            if value.get("is_pinned"):
                pinned_count += 1
            t = value.get("type", "unknown")
            types[t] = types.get(t, 0) + 1
            src = (value.get("metadata") or {}).get("source") or "unknown"
            sources[src] = sources.get(src, 0) + 1
            ts = value.get("created_at")
            if ts:
                try:
                    ts_dt = parse_iso_utc(ts)
                except ValueError:
                    # 损坏数据(非 ISO 字符串):跳过 oldest/newest 但仍计入 active_total
                    continue
                if oldest_dt is None or ts_dt < oldest_dt:
                    oldest_dt = ts_dt
                    oldest = ts
                if newest_dt is None or ts_dt > newest_dt:
                    newest_dt = ts_dt
                    newest = ts

        return {
            "total": active_total + forgotten_total,
            "active_total": active_total,
            "forgotten_total": forgotten_total,
            "pinned_count": pinned_count,
            "types": types,
            "sources": sources,
            "oldest": oldest,
            "newest": newest,
        }

    # ----- 生命周期 helpers(rc.2 新增,见 plans/misty-mapping-star.md)-----

    @staticmethod
    def _ns_to_prefix(ns: tuple) -> str:
        """与 langgraph 的 prefix 编码一致:tuple 用 '.' 拼接。

        生产数据已确认是这种格式:``("memories","user","uid") → "memories.user.uid"``。
        """
        return ".".join(ns)

    async def _put_metadata_only(self, ns: tuple, key: str, value: dict) -> None:
        """生命周期/元数据写入,跳过 re-embed。

        ``index=False`` 让 langgraph 不重新调 embedding 服务 —— 这是
        invariant #2(遗忘不依赖 embedding 服务)的实现关键。forget /
        pin / unpin / mark_goal_completed 都走这里。
        """
        store = get_store()
        await store.aput(ns, key, value, index=False)

    async def _put_with_index(self, ns: tuple, key: str, value: dict) -> None:
        """带 embedding 的写入,会 re-embed。save / update content / revive 用。"""
        store = get_store()
        await store.aput(ns, key, value)

    async def _delete_vector(self, ns: tuple, key: str) -> bool:
        """硬删该 (ns, key) 的所有 field 向量行。

        严格用 ``(prefix, key)`` 复合条件 —— store_vectors 主键是
        ``(prefix, key, field_name)``,只用 key 过滤会跨 namespace 误删。
        当前生产数据 key 是 UUID4 实际不冲突,但代码层面必须严谨。

        失败仅 logger.warning,不 raise。invariant #2 要求遗忘对 vector
        故障是容错的;读路径的 ``_ensure_no_orphan_vector`` 会兜底重试。
        """
        prefix = self._ns_to_prefix(ns)
        try:
            async with pool.connection() as conn:
                await conn.execute(
                    "DELETE FROM store_vectors WHERE prefix = %s AND key = %s",
                    (prefix, key),
                )
            return True
        except Exception as e:
            # store_vectors 表可能未配置(无 embedding),或 vector 服务 down
            logger.warning(
                "vector delete failed prefix=%s key=%s: %s", prefix, key, e
            )
            return False

    async def _ensure_no_orphan_vector(
        self, ns: tuple, key: str, value: dict
    ) -> None:
        """读路径遇到 non-active 候选时,best-effort 重试一次 vector 删除。

        invariant #1 的兜底 —— 如果 transition 时 vector 删除失败、或者
        某些极端场景导致 forgotten 行的 vector 残留(例如 embedding
        服务恢复后又意外重 embed),只要这条记忆出现在任何读路径的
        候选集里,就会触发这次 best-effort 清理。幂等,失败仅 warn。
        """
        if not is_active(value):
            await self._delete_vector(ns, key)

    async def _transition_to_forgotten(
        self,
        ns: tuple,
        key: str,
        value: dict,
        reason: str,
        principal: Principal,
        *,
        audit_trigger: str = "lazy_check",
    ) -> None:
        """从 active 转到 forgotten:kv 软标 + vector 硬删 + 审计。

        kv 是权威状态(invariant #1):即便 vector 删除失败,is_active
        过滤会防止 forgotten 行返回业务面;读路径的
        _ensure_no_orphan_vector 还会再试一次清理。

        ``audit_trigger`` 用于在 audit_events.details 里区分这次 transition
        的来源(``lazy_check`` / ``manual`` / ``goal_completed`` /
        ``unpin_evaluation``),便于追溯。
        """
        new_value = {
            **value,
            "lifecycle": "forgotten",
            "forgotten_at": utc_now_iso(),
            "forgotten_reason": reason,
            "updated_at": utc_now_iso(),
        }
        await self._put_metadata_only(ns, key, new_value)
        await self._delete_vector(ns, key)
        await self._audit.log_event(
            action="memory.forget",
            resource_type="memory",
            user_id=principal.user_id,
            resource_id=key,
            details={"reason": reason, "trigger": audit_trigger},
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )

    # ----- 三层 get(吸收 review v2 #3)-----

    async def get_active(
        self, key: str, *, principal: Principal
    ) -> Optional[MemoryRecord]:
        """默认读取:lazy 检查 + 仅返 active。

        - 不存在 → None
        - 已 forgotten → 触发 _ensure_no_orphan_vector,返 None
        - active 但命中遗忘条件 → transition 后返 None
        - active 且未命中 → 返回 record

        REST 默认路径、chat tool 的 get 都用这个。无审计(高频读不应灌爆)。
        """
        store = get_store()
        ns = self._ns(principal)
        item = await store.aget(ns, key)
        if item is None:
            return None
        value = item.value or {}
        if not is_active(value):
            await self._ensure_no_orphan_vector(ns, key, value)
            return None
        reason = evaluate_forget_reason(value, datetime.now(timezone.utc))
        if reason:
            await self._transition_to_forgotten(ns, key, value, reason, principal)
            return None
        return self._to_record(item)

    async def get_raw(self, key: str, *, principal: Principal):
        """内部用:返回原始 Item(无 lazy 状态机,无审计)。

        revive / forget / set_pinned / mark_goal_completed 在执行写操作前
        需要看到记忆的原始状态,如果走 ``get_active`` 一条已过期 active
        的记忆会先被 transition 掉,导致写操作误判"不存在"。

        Returns:
            原始 langgraph store Item,或 None(不存在)。
        """
        store = get_store()
        ns = self._ns(principal)
        return await store.aget(ns, key)

    async def get_detail(
        self,
        key: str,
        *,
        principal: Principal,
        include_forgotten: bool = False,
    ) -> Optional[MemoryRecord]:
        """REST 详情抽屉用:可包含 forgotten 详情。

        - active 且未命中遗忘条件 → 直接返
        - active 但命中遗忘条件 → 先 transition,然后:
          - include_forgotten=True → 重读后返新 forgotten 详情
          - include_forgotten=False → 返 None(行为同 get_active)
        - 已 forgotten → include_forgotten 控制是否返(顺手做 orphan 清理)
        """
        store = get_store()
        ns = self._ns(principal)
        item = await store.aget(ns, key)
        if item is None:
            return None
        value = item.value or {}
        if is_active(value):
            reason = evaluate_forget_reason(value, datetime.now(timezone.utc))
            if reason:
                await self._transition_to_forgotten(ns, key, value, reason, principal)
                if not include_forgotten:
                    return None
                item = await store.aget(ns, key)  # 重读最新 forgotten 状态
        else:
            await self._ensure_no_orphan_vector(ns, key, value)
            if not include_forgotten:
                return None
        return self._to_record(item) if item else None

    # ----- 写路径状态机(rc.2,见 plans/misty-mapping-star.md Phase 4)-----

    async def forget(
        self,
        key: str,
        *,
        principal: Principal,
        reason: Literal["manual", "superseded"] = "manual",
        superseded_by: Optional[str] = None,
    ) -> bool:
        """手动 forget(可恢复)—— 与 ``delete``(硬删不可恢复)语义不同。

        UI 上的"忘记"按钮和 chat agent 在用户表达"暂时不需要这条"时调
        这个。可通过 ``revive`` 恢复。

        Returns:
            True 表示成功 transition;False 表示记忆不存在或已经是 forgotten。
        """
        ns = self._ns(principal)
        item = await self.get_raw(key, principal=principal)
        if item is None:
            return False
        value = item.value or {}
        if not is_active(value):
            return False  # 已是 forgotten,no-op

        # superseded 的特殊语义:在 value 里记录指针
        if reason == "superseded" and superseded_by:
            value = {**value, "superseded_by": superseded_by}

        await self._transition_to_forgotten(
            ns, key, value, reason, principal, audit_trigger="manual"
        )
        return True

    async def revive(
        self,
        key: str,
        *,
        principal: Principal,
        new_expires_at: Optional[str] = None,
        new_expires_in_days: Optional[float] = None,
        clear_policy: bool = False,
        pin_after_revive: bool = False,
    ) -> Optional[MemoryRecord]:
        """从 forgotten 恢复到 active。

        invariant #3:revive 后必须能稳定停留在 active 一段时间。具体:
        - 无 ``forget_policy``:直接恢复
        - TTL forgotten:必须传以下任一,否则 ValueError
            * ``new_expires_at`` —— 提供新的(未来)UTC ISO 过期时间
            * ``new_expires_in_days`` —— 相对天数(后端转 ISO),与 new_expires_at 互斥
            * ``clear_policy=True`` —— 直接清空 policy(变永久记忆)
            * ``pin_after_revive=True`` —— **隐含 clear_policy**(详见下)
        - Goal forgotten(completed/max_age):清 ``completed`` / ``completed_at``,
          并刷新 ``created_at`` 让 max_age 重新计时

        ``pin_after_revive=True`` 隐含 clear_policy 的原因(invariant #3 的
        transitive 防护):若不清 policy,过期 expires_at 仍留在记忆里,后续
        ``set_pinned(False)`` 会立即触发 unpin_evaluation 重新 forgotten —
        用户从感知上"刚 revive 又被 forgotten"。显式传 ``new_expires_at``
        或 ``clear_policy=True`` 时按用户意图执行,不再自动 clear。

        revive 调 ``_put_with_index``,会重新 embed,vector 行重建 —— 这是
        混合方案"恢复后语义检索能用"的关键。

        Args:
            new_expires_at: 已校验过的 UTC ISO(REST/tool 层调
                ``validate_future_utc`` 后传入),与 ``new_expires_in_days`` 互斥
            new_expires_in_days: 相对天数(>0),后端转 UTC ISO
        """
        # 入参互斥校验 + 相对时间转换
        if new_expires_at is not None and new_expires_in_days is not None:
            raise ValueError("new_expires_at 与 new_expires_in_days 互斥")
        if new_expires_in_days is not None:
            new_expires_at = in_days_to_iso(new_expires_in_days)

        # pin_after_revive 隐含 clear_policy(invariant #3 transitive 防护):
        # 否则后续 unpin 会被残留过期 TTL 立刻再 forgotten。用户显式传
        # new_expires_at 或 clear_policy 时,以显式选择为准。
        if pin_after_revive and not new_expires_at and not clear_policy:
            clear_policy = True

        ns = self._ns(principal)
        item = await self.get_raw(key, principal=principal)
        if item is None:
            return None
        value = item.value or {}
        if value.get("lifecycle") != "forgotten":
            # active 或异常状态都不 revive,no-op 返回当前
            return self._to_record(item)

        new_value = dict(value)
        new_value.update({
            "lifecycle": "active",
            "forgotten_at": None,
            "forgotten_reason": None,
            "revived_at": utc_now_iso(),
            "updated_at": utc_now_iso(),
        })
        if pin_after_revive:
            new_value["is_pinned"] = True

        # 关键:按 policy 类型重置,保证 invariant #3
        fp = value.get("forget_policy")
        if clear_policy:
            new_value["forget_policy"] = None
        elif fp:
            kind = fp.get("kind")
            if kind == "ttl":
                if new_expires_at:
                    new_value["forget_policy"] = {**fp, "expires_at": new_expires_at}
                else:
                    # 不应该走到这里:pin_after_revive 已隐含 clear_policy。
                    # 兜底校验,防止 API 层绕过 schema 直接调 service。
                    raise ValueError(
                        "TTL forgotten 的 revive 必须传 new_expires_at / "
                        "new_expires_in_days / clear_policy / pin_after_revive 之一"
                    )
            elif kind == "goal":
                # 清 completed,刷新 created_at 让 max_age 重新计时
                new_value["forget_policy"] = {
                    **fp,
                    "completed": False,
                    "completed_at": None,
                }
                new_value["created_at"] = utc_now_iso()

        # 走 schema invariant 校验(type='goal' ↔ ForgetPolicyGoal 等)
        MemoryValue.model_validate(new_value)

        # 重 embed 重建 vector 行
        await self._put_with_index(ns, key, new_value)

        await self._audit.log_event(
            action="memory.revive",
            resource_type="memory",
            user_id=principal.user_id,
            resource_id=key,
            details={
                "had_policy_kind": fp.get("kind") if fp else None,
                "cleared_policy": clear_policy,
                "had_new_expires_at": new_expires_at is not None,
                "pinned": pin_after_revive,
            },
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )
        # 重读以反映最新状态
        store = get_store()
        refreshed = await store.aget(ns, key)
        return self._to_record(refreshed) if refreshed else None

    async def set_pinned(
        self, key: str, *, principal: Principal, pinned: bool
    ) -> Optional[MemoryRecord]:
        """切换 ``is_pinned``。

        关键行为(吸收 review v2 #6):**unpin 后立即重新评估**。
        若一条记忆原本 pin 着豁免了过期 TTL,unpin 的瞬间应该立刻 forgotten,
        而不是等下次读才触发 —— 否则用户在 UI 上 unpin 后还能看到它,语义
        混乱。审计行用 ``trigger='unpin_evaluation'`` 与 lazy_check 区分。
        """
        ns = self._ns(principal)
        item = await self.get_raw(key, principal=principal)
        if item is None:
            return None
        value = item.value or {}
        new_value = {**value, "is_pinned": pinned, "updated_at": utc_now_iso()}
        await self._put_metadata_only(ns, key, new_value)
        await self._audit.log_event(
            action="memory.pin" if pinned else "memory.unpin",
            resource_type="memory",
            user_id=principal.user_id,
            resource_id=key,
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )

        # unpin 后立即评估;若命中 forget reason 立刻 transition
        if not pinned and is_active(new_value):
            reason = evaluate_forget_reason(new_value, datetime.now(timezone.utc))
            if reason:
                await self._transition_to_forgotten(
                    ns, key, new_value, reason, principal,
                    audit_trigger="unpin_evaluation",
                )

        store = get_store()
        refreshed = await store.aget(ns, key)
        return self._to_record(refreshed) if refreshed else None

    async def mark_goal_completed(
        self, key: str, *, principal: Principal
    ) -> Optional[MemoryRecord]:
        """标记 goal 类记忆已完成 —— **立即** transition 到 forgotten。

        与 lazy 路径不同(那里要等下次读),这里在用户/agent 明确说"做完了"
        的瞬间就让记忆从检索池消失。审计写两行:
        - ``memory.goal_completed`` —— 意图(用户/agent 标记完成)
        - ``memory.forget`` (trigger='goal_completed') —— 状态变化

        非 goal 类型记忆调用本方法 → ValueError。
        """
        ns = self._ns(principal)
        item = await self.get_raw(key, principal=principal)
        if item is None:
            return None
        value = item.value or {}
        if not is_active(value):
            # 已 forgotten —— no-op,返回当前 record
            return self._to_record(item)

        fp = value.get("forget_policy") or {}
        if fp.get("kind") != "goal":
            raise ValueError("mark_goal_completed 仅对 goal 类型记忆有效")

        # 第一步:写 completed=True 元数据
        new_fp = {**fp, "completed": True, "completed_at": utc_now_iso()}
        intermediate = {**value, "forget_policy": new_fp, "updated_at": utc_now_iso()}
        await self._put_metadata_only(ns, key, intermediate)
        await self._audit.log_event(
            action="memory.goal_completed",
            resource_type="memory",
            user_id=principal.user_id,
            resource_id=key,
            details={"goal_description": fp.get("goal_description")},
            agent_id=principal.agent_id,
            principal_type=principal.type,
            source=principal.source,
        )

        # 第二步:立即 transition,审计 trigger="goal_completed"
        await self._transition_to_forgotten(
            ns, key, intermediate, "goal_completed", principal,
            audit_trigger="goal_completed",
        )

        store = get_store()
        refreshed = await store.aget(ns, key)
        return self._to_record(refreshed) if refreshed else None

    # ----- helper -----

    @staticmethod
    def _to_record(item) -> MemoryRecord:
        """从 langgraph store Item 构造 MemoryRecord。

        生命周期字段(rc.2)读取规则:
        - ``lifecycle`` 缺失 → 默认 'active'(老数据兼容)
        - ``forget_policy`` 是 JSON dict;调用方按 ``kind`` 分支
        - 时间戳裁剪到秒(YYYY-MM-DDTHH:MM:SS),前端友好
        """
        value = item.value or {}
        created_at = value.get("created_at", "")
        if created_at and len(created_at) >= 19:
            created_at = created_at[:19]
        updated_at = value.get("updated_at", "") or created_at
        if updated_at and len(updated_at) >= 19:
            updated_at = updated_at[:19]
        metadata = value.get("metadata") or {}

        # 生命周期字段 —— 老数据缺字段时默认值兼容
        forgotten_at = value.get("forgotten_at")
        if forgotten_at and len(forgotten_at) >= 19:
            forgotten_at = forgotten_at[:19]
        revived_at = value.get("revived_at")
        if revived_at and len(revived_at) >= 19:
            revived_at = revived_at[:19]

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
            # rc.2 lifecycle
            lifecycle=value.get("lifecycle", "active"),
            forget_policy=value.get("forget_policy"),
            forgotten_at=forgotten_at,
            forgotten_reason=value.get("forgotten_reason"),
            superseded_by=value.get("superseded_by"),
            is_pinned=bool(value.get("is_pinned", False)),
            revived_at=revived_at,
        )


# Module-level singleton
memory_service = MemoryService()
