"""Tests for memory.tools — chat tool factory + ttl-resolution helper.

Most logic is in MemoryService and tested in test_memory_service.py;
here we verify the tool wrappers correctly forward parameters and the
``_resolve_ttl_iso`` helper enforces mutual exclusion + future validation.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from sage.modules.memory import tools as memory_tools


def _future_iso(hours: int = 1) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


# =============================================================================
# _resolve_ttl_iso — used by both chat tools and MCP server save_memory
# =============================================================================


class TestResolveTtlIso:
    def test_no_args_returns_none(self):
        assert memory_tools._resolve_ttl_iso(None, None, None) is None

    def test_expires_at_passes_validate_future_utc(self):
        future = _future_iso(2)
        result = memory_tools._resolve_ttl_iso(future, None, None)
        # 输出是规范化的 UTC ISO
        dt = datetime.fromisoformat(result)
        assert dt.tzinfo is not None

    def test_expires_at_past_rejected(self):
        with pytest.raises(ValueError, match="must be in the future"):
            memory_tools._resolve_ttl_iso("2020-01-01T00:00:00+00:00", None, None)

    def test_expires_at_naive_rejected(self):
        with pytest.raises(ValueError, match="must include timezone"):
            memory_tools._resolve_ttl_iso("2030-01-01T00:00:00", None, None)

    def test_expires_in_hours_resolves(self):
        result = memory_tools._resolve_ttl_iso(None, 24, None)
        dt = datetime.fromisoformat(result)
        delta = dt - datetime.now(timezone.utc)
        assert timedelta(hours=23, minutes=59) < delta < timedelta(hours=24, seconds=2)

    def test_expires_in_days_resolves(self):
        result = memory_tools._resolve_ttl_iso(None, None, 7)
        dt = datetime.fromisoformat(result)
        delta = dt - datetime.now(timezone.utc)
        assert timedelta(days=6, hours=23) < delta < timedelta(days=7, seconds=2)

    def test_two_args_mutex(self):
        future = _future_iso()
        with pytest.raises(ValueError, match="互斥"):
            memory_tools._resolve_ttl_iso(future, 1, None)
        with pytest.raises(ValueError, match="互斥"):
            memory_tools._resolve_ttl_iso(None, 1, 1)
        with pytest.raises(ValueError, match="互斥"):
            memory_tools._resolve_ttl_iso(future, None, 1)


# =============================================================================
# create_memory_tools — verify tool list shape + forwarding
# =============================================================================


class TestCreateMemoryToolsShape:
    def test_returns_eight_tools(self):
        """rc.2:从 4 老工具扩展到 8 个(加 save_goal / mark_completed /
        pin / revive)。"""
        tools = memory_tools.create_memory_tools("u-1")
        assert len(tools) == 8
        names = {t.name for t in tools}
        # 老工具仍存在
        assert {"save_memory", "search_memory", "list_memories", "delete_memory"}.issubset(names)
        # 新工具
        assert {"save_goal_memory", "mark_memory_completed", "pin_memory", "revive_memory"}.issubset(names)


class TestSaveMemoryToolForwardsTtl:
    @pytest.mark.asyncio
    async def test_save_memory_with_expires_in_days_passes_ttl_policy(self):
        tools = memory_tools.create_memory_tools("u-1")
        save_tool = next(t for t in tools if t.name == "save_memory")
        with patch("sage.modules.memory.tools.memory_service.save",
                   new=AsyncMock(return_value="k-new")) as save_fn:
            result = await save_tool.ainvoke({
                "content": "x",
                "memory_type": "fact",
                "expires_in_days": 7,
            })
        assert "k-new" in result
        kwargs = save_fn.await_args.kwargs
        assert kwargs["forget_policy"] is not None
        assert kwargs["forget_policy"]["kind"] == "ttl"

    @pytest.mark.asyncio
    async def test_save_memory_no_expires_writes_permanent(self):
        tools = memory_tools.create_memory_tools("u-1")
        save_tool = next(t for t in tools if t.name == "save_memory")
        with patch("sage.modules.memory.tools.memory_service.save",
                   new=AsyncMock(return_value="k-1")) as save_fn:
            await save_tool.ainvoke({"content": "x"})
        # 永久记忆 forget_policy=None
        assert save_fn.await_args.kwargs["forget_policy"] is None

    @pytest.mark.asyncio
    async def test_save_memory_returns_error_on_invalid_ttl(self):
        """LLM 偶尔会传过去时间或 naive,工具层把 ValueError 包成友好消息
        而不是直接 propagate(语言模型看到 'X' 才知道下次重试)。"""
        tools = memory_tools.create_memory_tools("u-1")
        save_tool = next(t for t in tools if t.name == "save_memory")
        # 不需要 patch service —— ValueError 在 _resolve_ttl_iso 抛
        result = await save_tool.ainvoke({
            "content": "x",
            "expires_at": "2020-01-01T00:00:00+00:00",  # 已过去
        })
        assert "失败" in result or "fail" in result.lower()


class TestSaveGoalMemoryTool:
    @pytest.mark.asyncio
    async def test_constructs_goal_policy(self):
        tools = memory_tools.create_memory_tools("u-1")
        save_goal = next(t for t in tools if t.name == "save_goal_memory")
        with patch("sage.modules.memory.tools.memory_service.save",
                   new=AsyncMock(return_value="k-new")) as save_fn:
            await save_goal.ainvoke({
                "content": "提醒买牛奶",
                "goal_description": "用户已购买牛奶",
                "max_age_days": 30,
            })
        kwargs = save_fn.await_args.kwargs
        assert kwargs["memory_type"] == "goal"
        fp = kwargs["forget_policy"]
        assert fp["kind"] == "goal"
        assert fp["goal_description"] == "用户已购买牛奶"
        assert fp["completed"] is False
        assert fp["max_age_days"] == 30


class TestMarkMemoryCompletedTool:
    @pytest.mark.asyncio
    async def test_forwards_to_service(self):
        tools = memory_tools.create_memory_tools("u-1")
        mark = next(t for t in tools if t.name == "mark_memory_completed")
        with patch("sage.modules.memory.tools.memory_service.mark_goal_completed",
                   new=AsyncMock()) as fn:
            fn.return_value = type("R", (), {"key": "k-1", "lifecycle": "forgotten"})()
            result = await mark.ainvoke({"key": "k-1"})
        fn.assert_awaited_once()
        assert "k-1" in result

    @pytest.mark.asyncio
    async def test_value_error_returns_friendly_message(self):
        tools = memory_tools.create_memory_tools("u-1")
        mark = next(t for t in tools if t.name == "mark_memory_completed")
        with patch("sage.modules.memory.tools.memory_service.mark_goal_completed",
                   new=AsyncMock(side_effect=ValueError("仅对 goal 类型记忆"))):
            result = await mark.ainvoke({"key": "k-1"})
        assert "失败" in result


class TestReviveMemoryTool:
    @pytest.mark.asyncio
    async def test_forwards_relative_days(self):
        tools = memory_tools.create_memory_tools("u-1")
        revive = next(t for t in tools if t.name == "revive_memory")
        with patch("sage.modules.memory.tools.memory_service.revive",
                   new=AsyncMock()) as fn:
            fn.return_value = type("R", (), {"key": "k-1", "lifecycle": "active"})()
            await revive.ainvoke({"key": "k-1", "new_expires_in_days": 7})
        kwargs = fn.await_args.kwargs
        assert kwargs["new_expires_in_days"] == 7
        assert kwargs["new_expires_at"] is None


class TestPinMemoryTool:
    @pytest.mark.asyncio
    async def test_calls_set_pinned_true(self):
        tools = memory_tools.create_memory_tools("u-1")
        pin = next(t for t in tools if t.name == "pin_memory")
        with patch("sage.modules.memory.tools.memory_service.set_pinned",
                   new=AsyncMock()) as fn:
            fn.return_value = type("R", (), {"key": "k-1"})()
            await pin.ainvoke({"key": "k-1"})
        assert fn.await_args.kwargs["pinned"] is True
