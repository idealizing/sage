"""REST CRUD for the per-user memory store — /api/v1/memories.

The legacy ``/memory-viz`` module mounts at ``/api/v1/memory-viz`` and is
limited to PCA/UMAP/t-SNE visualization + a single DELETE endpoint that
inlines vector-cleanup. This router is the canonical management surface:
list with search/filter/pagination, get-by-key, create, partial update,
delete, and the rc.2 lifecycle endpoints (forget / revive / pin / unpin /
complete).

Principal scope: each endpoint builds ``Principal.user(user_id, source="web")``.
``MemoryService._ns`` namespaces by ``user_id`` so cross-user access is
structurally impossible — a user can only see and modify their own memory.

rc.2 lifecycle semantics (see plans/misty-mapping-star.md):
- ``GET /memories?lifecycle=active|forgotten|all`` filters by lifecycle;
  semantic search via ``query`` is **only** valid in ``active`` mode (vectors
  for forgotten records are hard-deleted), other modes degrade to KV scan +
  substring match.
- ``GET /memories/{key}?lifecycle=active|all`` controls whether the detail
  drawer can show forgotten records.
- ``POST /memories/{key}/{forget,revive,pin,unpin,complete}`` are explicit
  state transitions; ``revive`` of a TTL-forgotten record requires
  ``new_expires_at`` / ``new_expires_in_days`` / ``clear_policy`` /
  ``pin_after_revive`` (one of) to satisfy invariant #3.
"""
from __future__ import annotations

import urllib.parse
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from sage.modules.auth import get_current_user
from sage.modules.knowledge.services.principal import Principal
from sage.modules.memory.memory_service import MemoryRecord, memory_service
from sage.modules.memory.schemas import (
    MemoryCreateRequest,
    MemoryDetail,
    MemoryForgetRequest,
    MemoryListResponse,
    MemoryReviveRequest,
    MemoryStatsResponse,
    MemoryUpdateRequest,
)

router = APIRouter(prefix="/memories", tags=["记忆管理"])


def _principal(user: dict) -> Principal:
    return Principal.user(user["id"], source="web")


def _to_detail(record: MemoryRecord) -> MemoryDetail:
    """MemoryRecord → MemoryDetail 字段映射。

    rc.2 生命周期字段(lifecycle / forget_policy / forgotten_at / ...)同步
    映射,前端的徽章、详情抽屉、revive 弹窗都依赖这些字段。
    """
    return MemoryDetail(
        key=record.key,
        type=record.type,  # validated by Literal at construction; runtime safe
        content=record.content,
        keyword=record.keyword,
        confidence=record.confidence,
        source_session=record.source_session,
        source=record.source,
        entities=record.entities,
        metadata=record.metadata,
        created_at=record.created_at,
        updated_at=record.updated_at,
        score=record.score,
        # rc.2 lifecycle fields
        lifecycle=record.lifecycle,  # type: ignore[arg-type]
        forget_policy=record.forget_policy,
        forgotten_at=record.forgotten_at,
        forgotten_reason=record.forgotten_reason,
        superseded_by=record.superseded_by,
        is_pinned=record.is_pinned,
        revived_at=record.revived_at,
    )


def _policy_to_dict(policy) -> dict | None:
    """ForgetPolicy(union)pydantic 实例 → 持久化 dict;None 透传。"""
    if policy is None:
        return None
    return policy.model_dump()


# -----------------------------------------------------------------------------
# 列表 / 详情 / 统计
# -----------------------------------------------------------------------------


@router.get("", response_model=MemoryListResponse)
async def list_memories(
    query: str | None = Query(
        None,
        description=(
            "搜索关键词。语义检索仅在 lifecycle=active 时生效;"
            "lifecycle=forgotten/all 时退化为内容子串匹配("
            "已遗忘记忆的 vector 已硬删,无法语义命中)。"
        ),
    ),
    type: str | None = Query(None, description="记忆类型过滤"),
    source: str | None = Query(None, description="来源过滤 (chat/mcp/web)"),
    min_confidence: float | None = Query(None, ge=0.0, le=1.0),
    lifecycle: Literal["active", "forgotten", "all"] = Query(
        "active",
        description="生命周期过滤;默认仅 active(对应前端默认 tab)",
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: dict = Depends(get_current_user),
):
    """Paginated memory list with optional search and lifecycle filters.

    ``total`` reflects the count after filters but before pagination so
    the UI can render correct page counts.
    """
    records, total = await memory_service.list_paginated(
        principal=_principal(current_user),
        query=query,
        memory_type=type,
        source=source,
        min_confidence=min_confidence,
        page=page,
        page_size=page_size,
        lifecycle=lifecycle,
    )
    return MemoryListResponse(
        items=[_to_detail(r) for r in records],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/stats", response_model=MemoryStatsResponse)
async def get_memory_stats(current_user: dict = Depends(get_current_user)):
    """统计响应,含 active/forgotten/pinned 拆分(rc.2)。"""
    data = await memory_service.stats(principal=_principal(current_user))
    return MemoryStatsResponse(**data)


@router.post("", response_model=MemoryDetail, status_code=status.HTTP_201_CREATED)
async def create_memory(
    payload: MemoryCreateRequest,
    current_user: dict = Depends(get_current_user),
):
    """Manually create a memory.

    rc.2:转发 ``forget_policy`` / ``is_pinned`` 到 service 层(review #1
    修复)。``MemoryCreateRequest._resolve_ttl_input`` 已把 ``expires_at``
    / ``expires_in_hours`` / ``expires_in_days`` 收敛为 ``forget_policy``,
    所以这里只看 ``payload.forget_policy``。
    """
    principal = _principal(current_user)
    metadata = dict(payload.metadata or {})
    # Pin the source so this entry is filterable as a web-management write.
    metadata.setdefault("source", "web")

    try:
        key = await memory_service.save(
            payload.content,
            principal=principal,
            memory_type=payload.type,
            confidence=payload.confidence,
            source_session=payload.source_session,
            entities=payload.entities,
            metadata=metadata,
            forget_policy=_policy_to_dict(payload.forget_policy),
            is_pinned=payload.is_pinned,
        )
    except ValueError as e:
        # MemoryValue.model_validator 拒绝(如 type=goal 但缺 ForgetPolicyGoal)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        )

    # 用 get_active 而非 get(),保持一致的 lazy 检查路径
    record = await memory_service.get_active(key, principal=principal)
    if record is None:
        # Race: stored but lookup failed. Surface as 500 — the audit row
        # already records the write so the data is recoverable.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Memory was created but could not be read back",
        )
    return _to_detail(record)


@router.get("/{key:path}", response_model=MemoryDetail)
async def get_memory(
    key: str,
    lifecycle: Literal["active", "all"] = Query(
        "active",
        description="active(默认)走 get_active 含 lazy transition;all 用 get_detail 可返回 forgotten 详情",
    ),
    current_user: dict = Depends(get_current_user),
):
    """Fetch a single memory by key — used by the detail drawer.

    rc.2:默认 ``lifecycle=active`` 走 ``get_active``(lazy 检查 + 仅返
    active),修复 review #4 的"过期 active 记忆从 detail drawer 漏出";
    ``lifecycle=all`` 走 ``get_detail(include_forgotten=True)`` 让前端能
    展示已遗忘记忆的详情。
    """
    decoded = urllib.parse.unquote(key)
    principal = _principal(current_user)
    if lifecycle == "active":
        record = await memory_service.get_active(decoded, principal=principal)
    else:
        record = await memory_service.get_detail(
            decoded, principal=principal, include_forgotten=True
        )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found",
        )
    return _to_detail(record)


@router.patch("/{key:path}", response_model=MemoryDetail)
async def update_memory(
    key: str,
    payload: MemoryUpdateRequest,
    current_user: dict = Depends(get_current_user),
):
    """Partial update — only non-None fields are applied.

    rc.2(review #2):转发 ``forget_policy`` / ``is_pinned`` 到 service
    层。仅元数据变更不触发 re-embed(service 层用 ``_put_metadata_only``)。
    Content 变更仍 re-embed。
    """
    decoded = urllib.parse.unquote(key)
    try:
        record = await memory_service.update(
            decoded,
            principal=_principal(current_user),
            content=payload.content,
            confidence=payload.confidence,
            entities=payload.entities,
            metadata=payload.metadata,
            forget_policy=_policy_to_dict(payload.forget_policy),
            is_pinned=payload.is_pinned,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found",
        )
    return _to_detail(record)


@router.delete("/{key:path}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    key: str,
    current_user: dict = Depends(get_current_user),
):
    """硬删除(不可恢复)。

    与 ``POST /memories/{key}/forget``(可恢复)语义不同。前端在用户明确
    选择"永久删除"时调这个,在用户选"忘记/搁置"时调 ``forget``。
    """
    decoded = urllib.parse.unquote(key)
    await memory_service.delete(decoded, principal=_principal(current_user))
    return None


# -----------------------------------------------------------------------------
# 生命周期端点(rc.2)
# -----------------------------------------------------------------------------


@router.post("/{key:path}/forget", response_model=MemoryDetail)
async def forget_memory(
    key: str,
    payload: MemoryForgetRequest | None = None,
    current_user: dict = Depends(get_current_user),
):
    """手动 forget(可恢复)—— 转 lifecycle='forgotten',vector 硬删。

    可通过 ``POST /memories/{key}/revive`` 恢复。``reason`` 默认 'manual';
    'superseded' 时可传 ``superseded_by`` 指向接替的 key。
    """
    decoded = urllib.parse.unquote(key)
    principal = _principal(current_user)
    payload = payload or MemoryForgetRequest()
    ok = await memory_service.forget(
        decoded,
        principal=principal,
        reason=payload.reason,
        superseded_by=payload.superseded_by,
    )
    if not ok:
        # 不存在或已是 forgotten —— 后者实际上是幂等成功,但服务层返回 False
        # 区分不开;客户端可以接受 404 含义为"无 active 记忆可 forget"。
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found or already forgotten",
        )
    record = await memory_service.get_detail(
        decoded, principal=principal, include_forgotten=True
    )
    if record is None:
        # 极小概率竞态(forget 成功后立即被 delete)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Memory forgotten but could not be read back",
        )
    return _to_detail(record)


@router.post("/{key:path}/revive", response_model=MemoryDetail)
async def revive_memory(
    key: str,
    payload: MemoryReviveRequest | None = None,
    current_user: dict = Depends(get_current_user),
):
    """从 forgotten 恢复到 active。

    invariant #3:对 TTL 类记忆,必须传 ``new_expires_at`` /
    ``new_expires_in_days`` / ``clear_policy`` / ``pin_after_revive`` 之一,
    否则 service 层抛 ValueError → 400。
    """
    decoded = urllib.parse.unquote(key)
    principal = _principal(current_user)
    payload = payload or MemoryReviveRequest()
    try:
        record = await memory_service.revive(
            decoded,
            principal=principal,
            new_expires_at=payload.new_expires_at,
            new_expires_in_days=payload.new_expires_in_days,
            clear_policy=payload.clear_policy,
            pin_after_revive=payload.pin_after_revive,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found",
        )
    return _to_detail(record)


@router.post("/{key:path}/pin", response_model=MemoryDetail)
async def pin_memory(
    key: str,
    current_user: dict = Depends(get_current_user),
):
    """钉选记忆,豁免所有自动遗忘条件。"""
    decoded = urllib.parse.unquote(key)
    record = await memory_service.set_pinned(
        decoded, principal=_principal(current_user), pinned=True
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found"
        )
    return _to_detail(record)


@router.post("/{key:path}/unpin", response_model=MemoryDetail)
async def unpin_memory(
    key: str,
    current_user: dict = Depends(get_current_user),
):
    """取消钉选 —— 立即重新评估遗忘条件,过期 TTL 等会立刻 forgotten。"""
    decoded = urllib.parse.unquote(key)
    record = await memory_service.set_pinned(
        decoded, principal=_principal(current_user), pinned=False
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found"
        )
    return _to_detail(record)


@router.post("/{key:path}/complete", response_model=MemoryDetail)
async def complete_goal_memory(
    key: str,
    current_user: dict = Depends(get_current_user),
):
    """标记目标记忆已完成 —— 立即从检索池移除,可通过 revive 恢复。

    仅对 ``type='goal'`` 记忆有效;其他类型 → 400。
    """
    decoded = urllib.parse.unquote(key)
    principal = _principal(current_user)
    try:
        record = await memory_service.mark_goal_completed(
            decoded, principal=principal
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found"
        )
    return _to_detail(record)
