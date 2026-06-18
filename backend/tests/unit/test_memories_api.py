"""Tests for /api/v1/memories REST endpoints.

Pattern follows test_mcp_api.py:直接调 endpoint 函数(避开 ASGI 反序列化),
patch memory_service。重点验证 review 修复:
- #1 create_memory 转发 forget_policy + is_pinned
- #2 update_memory 转发 forget_policy + is_pinned
- #4 get_memory 走 get_active 而非 get(),lifecycle=all 时走 get_detail
- #8 list_memories 转发 lifecycle 参数

以及 rc.2 新增的 5 个生命周期端点。
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from sage.modules.memory import memories_api
from sage.modules.memory.memory_service import MemoryRecord
from sage.modules.memory.schemas import (
    ForgetPolicyGoal,
    ForgetPolicyTTL,
    MemoryCreateRequest,
    MemoryForgetRequest,
    MemoryReviveRequest,
    MemoryUpdateRequest,
)


def _user(user_id: str = "u-1") -> dict:
    return {"id": user_id, "username": "alice", "display_name": "Alice"}


def _mk_record(**overrides) -> MemoryRecord:
    """Build a MemoryRecord with sensible defaults."""
    base = dict(
        key="k-1",
        content="x",
        type="fact",
        confidence=0.9,
        created_at="2026-06-15T00:00:00",
        updated_at="2026-06-15T00:00:00",
        keyword="kw",
        source_session=None,
        source="web",
        entities=[],
        metadata={"source": "web"},
        lifecycle="active",
        forget_policy=None,
        forgotten_at=None,
        forgotten_reason=None,
        superseded_by=None,
        is_pinned=False,
        revived_at=None,
    )
    base.update(overrides)
    return MemoryRecord(**base)


def _future_iso(hours: int = 24) -> str:
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


# =============================================================================
# list_memories — review #8(lifecycle 参数)
# =============================================================================


class TestListMemories:
    @pytest.mark.asyncio
    async def test_default_lifecycle_active_forwarded(self):
        with patch.object(memories_api.memory_service, "list_paginated",
                          new=AsyncMock(return_value=([_mk_record()], 1))) as fn:
            await memories_api.list_memories(
                query=None, type=None, source=None, min_confidence=None,
                lifecycle="active", page=1, page_size=50,
                current_user=_user(),
            )
        kwargs = fn.await_args.kwargs
        assert kwargs["lifecycle"] == "active"

    @pytest.mark.asyncio
    async def test_lifecycle_forgotten_forwarded(self):
        with patch.object(memories_api.memory_service, "list_paginated",
                          new=AsyncMock(return_value=([], 0))) as fn:
            await memories_api.list_memories(
                query="x", type=None, source=None, min_confidence=None,
                lifecycle="forgotten", page=1, page_size=50,
                current_user=_user(),
            )
        assert fn.await_args.kwargs["lifecycle"] == "forgotten"
        assert fn.await_args.kwargs["query"] == "x"

    @pytest.mark.asyncio
    async def test_lifecycle_all_forwarded(self):
        with patch.object(memories_api.memory_service, "list_paginated",
                          new=AsyncMock(return_value=([], 0))) as fn:
            await memories_api.list_memories(
                query=None, type=None, source=None, min_confidence=None,
                lifecycle="all", page=1, page_size=50,
                current_user=_user(),
            )
        assert fn.await_args.kwargs["lifecycle"] == "all"


# =============================================================================
# create_memory — review #1(forget_policy + is_pinned)
# =============================================================================


class TestCreateMemory:
    @pytest.mark.asyncio
    async def test_forwards_ttl_policy_to_save(self):
        """expires_in_days → MemoryCreateRequest 转 forget_policy → service.save 收到。"""
        payload = MemoryCreateRequest(content="x", expires_in_days=7)
        with patch.object(memories_api.memory_service, "save",
                          new=AsyncMock(return_value="k-1")) as save_fn, \
             patch.object(memories_api.memory_service, "get_active",
                          new=AsyncMock(return_value=_mk_record())):
            await memories_api.create_memory(payload, current_user=_user())
        kwargs = save_fn.await_args.kwargs
        # service.save 收到的 forget_policy 是 dict
        assert kwargs["forget_policy"] is not None
        assert kwargs["forget_policy"]["kind"] == "ttl"
        assert kwargs["is_pinned"] is False

    @pytest.mark.asyncio
    async def test_forwards_goal_policy(self):
        payload = MemoryCreateRequest(
            type="goal",
            content="提醒买牛奶",
            forget_policy=ForgetPolicyGoal(goal_description="买完了"),
        )
        with patch.object(memories_api.memory_service, "save",
                          new=AsyncMock(return_value="k-1")) as save_fn, \
             patch.object(memories_api.memory_service, "get_active",
                          new=AsyncMock(return_value=_mk_record(type="goal"))):
            await memories_api.create_memory(payload, current_user=_user())
        kwargs = save_fn.await_args.kwargs
        assert kwargs["memory_type"] == "goal"
        assert kwargs["forget_policy"]["kind"] == "goal"
        assert kwargs["forget_policy"]["goal_description"] == "买完了"

    @pytest.mark.asyncio
    async def test_forwards_is_pinned(self):
        payload = MemoryCreateRequest(content="x", is_pinned=True)
        with patch.object(memories_api.memory_service, "save",
                          new=AsyncMock(return_value="k-1")) as save_fn, \
             patch.object(memories_api.memory_service, "get_active",
                          new=AsyncMock(return_value=_mk_record(is_pinned=True))):
            await memories_api.create_memory(payload, current_user=_user())
        assert save_fn.await_args.kwargs["is_pinned"] is True

    @pytest.mark.asyncio
    async def test_value_error_returns_400(self):
        """schema 拒绝(如 type=goal 缺 ForgetPolicyGoal)→ 400 而非 500。

        注:此处 schema 层 MemoryCreateRequest 本身就会抛 ValidationError;
        但服务层 save 也可能因 race / 编程错误抛 ValueError —— 路由把它转 400。
        """
        payload = MemoryCreateRequest(content="x")  # 合法 payload
        with patch.object(memories_api.memory_service, "save",
                          new=AsyncMock(side_effect=ValueError("bad shape"))):
            with pytest.raises(HTTPException) as exc:
                await memories_api.create_memory(payload, current_user=_user())
            assert exc.value.status_code == 400


# =============================================================================
# update_memory — review #2(forget_policy + is_pinned)
# =============================================================================


class TestUpdateMemory:
    @pytest.mark.asyncio
    async def test_forwards_forget_policy_to_update(self):
        payload = MemoryUpdateRequest(
            forget_policy=ForgetPolicyTTL(expires_at=_future_iso())
        )
        with patch.object(memories_api.memory_service, "update",
                          new=AsyncMock(return_value=_mk_record())) as fn:
            await memories_api.update_memory("k-1", payload, current_user=_user())
        kwargs = fn.await_args.kwargs
        assert kwargs["forget_policy"] is not None
        assert kwargs["forget_policy"]["kind"] == "ttl"

    @pytest.mark.asyncio
    async def test_forwards_is_pinned_to_update(self):
        payload = MemoryUpdateRequest(is_pinned=True)
        with patch.object(memories_api.memory_service, "update",
                          new=AsyncMock(return_value=_mk_record(is_pinned=True))) as fn:
            await memories_api.update_memory("k-1", payload, current_user=_user())
        assert fn.await_args.kwargs["is_pinned"] is True

    @pytest.mark.asyncio
    async def test_update_forgotten_returns_400(self):
        """service.update 抛 ValueError(forgotten 拒绝)→ 400。"""
        payload = MemoryUpdateRequest(content="new")
        with patch.object(memories_api.memory_service, "update",
                          new=AsyncMock(side_effect=ValueError("forgotten"))):
            with pytest.raises(HTTPException) as exc:
                await memories_api.update_memory("k-1", payload, current_user=_user())
            assert exc.value.status_code == 400

    @pytest.mark.asyncio
    async def test_404_when_record_missing(self):
        payload = MemoryUpdateRequest(content="new")
        with patch.object(memories_api.memory_service, "update",
                          new=AsyncMock(return_value=None)):
            with pytest.raises(HTTPException) as exc:
                await memories_api.update_memory("missing", payload, current_user=_user())
            assert exc.value.status_code == 404


# =============================================================================
# get_memory — review #4(默认 get_active,lifecycle=all 用 get_detail)
# =============================================================================


class TestGetMemory:
    @pytest.mark.asyncio
    async def test_default_uses_get_active(self):
        """默认 lifecycle='active' 走 get_active(含 lazy 检查)。"""
        with patch.object(memories_api.memory_service, "get_active",
                          new=AsyncMock(return_value=_mk_record())) as get_active, \
             patch.object(memories_api.memory_service, "get_detail",
                          new=AsyncMock()) as get_detail:
            await memories_api.get_memory(
                "k-1", lifecycle="active", current_user=_user()
            )
        get_active.assert_awaited_once()
        get_detail.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_lifecycle_all_uses_get_detail(self):
        with patch.object(memories_api.memory_service, "get_active",
                          new=AsyncMock()) as get_active, \
             patch.object(memories_api.memory_service, "get_detail",
                          new=AsyncMock(return_value=_mk_record(lifecycle="forgotten"))) as get_detail:
            await memories_api.get_memory(
                "k-1", lifecycle="all", current_user=_user()
            )
        get_detail.assert_awaited_once()
        # 必须传 include_forgotten=True
        assert get_detail.await_args.kwargs["include_forgotten"] is True
        get_active.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_404_when_active_missing_or_already_forgotten(self):
        """get_active 返 None(不存在 OR 已 forgotten)→ 404。"""
        with patch.object(memories_api.memory_service, "get_active",
                          new=AsyncMock(return_value=None)):
            with pytest.raises(HTTPException) as exc:
                await memories_api.get_memory(
                    "k-1", lifecycle="active", current_user=_user()
                )
            assert exc.value.status_code == 404


# =============================================================================
# 5 个生命周期端点 —— rc.2 新增
# =============================================================================


class TestForgetEndpoint:
    @pytest.mark.asyncio
    async def test_default_reason_manual(self):
        with patch.object(memories_api.memory_service, "forget",
                          new=AsyncMock(return_value=True)) as fn, \
             patch.object(memories_api.memory_service, "get_detail",
                          new=AsyncMock(return_value=_mk_record(lifecycle="forgotten",
                                                                 forgotten_reason="manual"))):
            await memories_api.forget_memory(
                "k-1", payload=None, current_user=_user()
            )
        kwargs = fn.await_args.kwargs
        assert kwargs["reason"] == "manual"
        assert kwargs["superseded_by"] is None

    @pytest.mark.asyncio
    async def test_superseded_payload(self):
        payload = MemoryForgetRequest(reason="superseded", superseded_by="k-new")
        with patch.object(memories_api.memory_service, "forget",
                          new=AsyncMock(return_value=True)) as fn, \
             patch.object(memories_api.memory_service, "get_detail",
                          new=AsyncMock(return_value=_mk_record(lifecycle="forgotten"))):
            await memories_api.forget_memory("k-1", payload=payload, current_user=_user())
        kwargs = fn.await_args.kwargs
        assert kwargs["reason"] == "superseded"
        assert kwargs["superseded_by"] == "k-new"

    @pytest.mark.asyncio
    async def test_404_when_already_forgotten(self):
        """service.forget 返 False(不存在或已 forgotten)→ 404。"""
        with patch.object(memories_api.memory_service, "forget",
                          new=AsyncMock(return_value=False)):
            with pytest.raises(HTTPException) as exc:
                await memories_api.forget_memory(
                    "k-1", payload=None, current_user=_user()
                )
            assert exc.value.status_code == 404


class TestReviveEndpoint:
    @pytest.mark.asyncio
    async def test_forwards_relative_days(self):
        payload = MemoryReviveRequest(new_expires_in_days=7)
        with patch.object(memories_api.memory_service, "revive",
                          new=AsyncMock(return_value=_mk_record())) as fn:
            await memories_api.revive_memory("k-1", payload=payload, current_user=_user())
        kwargs = fn.await_args.kwargs
        assert kwargs["new_expires_in_days"] == 7
        assert kwargs["new_expires_at"] is None

    @pytest.mark.asyncio
    async def test_forwards_clear_policy(self):
        payload = MemoryReviveRequest(clear_policy=True)
        with patch.object(memories_api.memory_service, "revive",
                          new=AsyncMock(return_value=_mk_record())) as fn:
            await memories_api.revive_memory("k-1", payload=payload, current_user=_user())
        assert fn.await_args.kwargs["clear_policy"] is True

    @pytest.mark.asyncio
    async def test_value_error_returns_400(self):
        """TTL revive 不带任何参数 → service 抛 ValueError → 400。"""
        payload = MemoryReviveRequest()
        with patch.object(memories_api.memory_service, "revive",
                          new=AsyncMock(side_effect=ValueError("TTL forgotten 必须..."))):
            with pytest.raises(HTTPException) as exc:
                await memories_api.revive_memory(
                    "k-1", payload=payload, current_user=_user()
                )
            assert exc.value.status_code == 400


class TestPinUnpinEndpoints:
    @pytest.mark.asyncio
    async def test_pin_calls_set_pinned_true(self):
        with patch.object(memories_api.memory_service, "set_pinned",
                          new=AsyncMock(return_value=_mk_record(is_pinned=True))) as fn:
            await memories_api.pin_memory("k-1", current_user=_user())
        assert fn.await_args.kwargs["pinned"] is True

    @pytest.mark.asyncio
    async def test_unpin_calls_set_pinned_false(self):
        with patch.object(memories_api.memory_service, "set_pinned",
                          new=AsyncMock(return_value=_mk_record(is_pinned=False))) as fn:
            await memories_api.unpin_memory("k-1", current_user=_user())
        assert fn.await_args.kwargs["pinned"] is False


class TestCompleteGoalEndpoint:
    @pytest.mark.asyncio
    async def test_completes_goal(self):
        with patch.object(memories_api.memory_service, "mark_goal_completed",
                          new=AsyncMock(return_value=_mk_record(
                              type="goal",
                              lifecycle="forgotten",
                              forgotten_reason="goal_completed",
                          ))) as fn:
            result = await memories_api.complete_goal_memory("k-1", current_user=_user())
        fn.assert_awaited_once()
        assert result.type == "goal"
        assert result.lifecycle == "forgotten"

    @pytest.mark.asyncio
    async def test_non_goal_returns_400(self):
        """service 抛 ValueError(非 goal 类型)→ 400。"""
        with patch.object(memories_api.memory_service, "mark_goal_completed",
                          new=AsyncMock(side_effect=ValueError("仅对 goal 类型记忆"))):
            with pytest.raises(HTTPException) as exc:
                await memories_api.complete_goal_memory("k-1", current_user=_user())
            assert exc.value.status_code == 400
