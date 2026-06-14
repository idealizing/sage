"""Unit tests for MemoryService.

Focus:
  - Namespace derived from principal.user_id (agent uses bound user)
  - Each method writes an audit_events row with the standard provenance columns
  - Search / list / delete all flow through the same get_store() singleton
"""
import importlib
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from sage.modules.knowledge.services.principal import Principal

# Import the module via importlib to bypass the singleton re-export in
# sage.modules.memory/__init__.py (which would shadow the submodule on
# attribute access via `import X as Y`).
ms_mod = importlib.import_module("sage.modules.memory.memory_service")


def _make_store_item(key: str, value: dict, score: float = 0.9):
    item = MagicMock()
    item.key = key
    item.value = value
    item.score = score
    return item


class TestSearch:
    @pytest.mark.asyncio
    async def test_user_uses_user_namespace(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=[
                _make_store_item("k-1", {"content": "hello", "type": "fact",
                                        "confidence": 0.9, "created_at": "2026-01-01T00:00:00"})
            ])
            gs.return_value = store
            results = await ms_mod.memory_service.search(
                "q", principal=Principal.user("u-1"), limit=3
            )
            assert len(results) == 1
            assert results[0].key == "k-1"
            assert results[0].content == "hello"
            # Namespace check
            call = store.asearch.await_args
            assert call.args[0] == ("memories", "user", "u-1")
            assert call.kwargs == {"query": "q", "limit": 3}
            # Audit
            audit.log_event.assert_awaited_once()
            kwargs = audit.log_event.await_args.kwargs
            assert kwargs["action"] == "memory.read"
            assert kwargs["user_id"] == "u-1"
            assert kwargs["agent_id"] is None
            assert kwargs["principal_type"] == "user"
            assert kwargs["source"] == "web"

    @pytest.mark.asyncio
    async def test_agent_uses_bound_user_namespace(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=[])
            gs.return_value = store
            await ms_mod.memory_service.search("q", principal=Principal.agent("a-1", "u-1"))
            ns = store.asearch.await_args.args[0]
            assert ns == ("memories", "user", "u-1")  # bound user, NOT agent
            kwargs = audit.log_event.await_args.kwargs
            assert kwargs["agent_id"] == "a-1"
            assert kwargs["principal_type"] == "agent"
            assert kwargs["source"] == "mcp"


class TestSave:
    @pytest.mark.asyncio
    async def test_save_user_writes_to_user_namespace(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service._extract_keyword_with_llm",
                   new=AsyncMock(return_value="kw")), \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.aput = AsyncMock()
            gs.return_value = store
            key = await ms_mod.memory_service.save(
                "user likes Python", principal=Principal.user("u-1"),
                memory_type="preference", confidence=0.95,
            )
            assert isinstance(key, str) and len(key) == 36  # uuid4
            call = store.aput.await_args
            assert call.args[0] == ("memories", "user", "u-1")
            assert call.args[1] == key
            value = call.args[2]
            assert value["content"] == "user likes Python"
            assert value["type"] == "preference"
            assert value["keyword"] == "kw"
            assert value["confidence"] == 0.95
            # Audit
            kwargs = audit.log_event.await_args.kwargs
            assert kwargs["action"] == "memory.write"
            assert kwargs["resource_id"] == key
            assert kwargs["principal_type"] == "user"

    @pytest.mark.asyncio
    async def test_save_agent_carries_mcp_source(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service._extract_keyword_with_llm",
                   new=AsyncMock(return_value="kw")), \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.save("x", principal=Principal.agent("a-1", "u-1"))
            kwargs = audit.log_event.await_args.kwargs
            assert kwargs["agent_id"] == "a-1"
            assert kwargs["source"] == "mcp"


class TestList:
    @pytest.mark.asyncio
    async def test_list_with_type_filter(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=[
                _make_store_item("k-1", {"content": "a", "type": "preference", "confidence": 0.9,
                                        "created_at": "2026-01-01T00:00:00"}),
                _make_store_item("k-2", {"content": "b", "type": "fact", "confidence": 0.7,
                                        "created_at": "2026-01-02T00:00:00"}),
            ])
            gs.return_value = store
            results = await ms_mod.memory_service.list(
                principal=Principal.user("u-1"), memory_type="preference"
            )
            assert len(results) == 1
            assert results[0].key == "k-1"
            assert results[0].type == "preference"

    @pytest.mark.asyncio
    async def test_list_no_filter_returns_all(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=[
                _make_store_item(f"k-{i}", {"content": f"c{i}", "type": "fact",
                                            "confidence": 0.5, "created_at": "2026-01-01"})
                for i in range(3)
            ])
            gs.return_value = store
            results = await ms_mod.memory_service.list(principal=Principal.user("u-1"))
            assert len(results) == 3


class TestDelete:
    @pytest.mark.asyncio
    async def test_delete_uses_namespace_and_logs(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.adelete = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.delete("k-1", principal=Principal.user("u-1"))
            call = store.adelete.await_args
            assert call.args[0] == ("memories", "user", "u-1")
            assert call.args[1] == "k-1"
            kwargs = audit.log_event.await_args.kwargs
            assert kwargs["action"] == "memory.delete"
            assert kwargs["resource_id"] == "k-1"
            assert kwargs["principal_type"] == "user"


class TestKeywordExtraction:
    @pytest.mark.asyncio
    async def test_extract_keyword_llm_used_when_available(self):
        with patch("sage.modules.memory.memory_service.ChatOpenAI") as MockLLM:
            instance = AsyncMock()
            instance.ainvoke = AsyncMock(return_value=MagicMock(content="Python"))
            MockLLM.return_value = instance
            kw = await ms_mod._extract_keyword_with_llm("user likes Python programming", "preference")
            assert kw == "Python"

    @pytest.mark.asyncio
    async def test_extract_keyword_strips_prefix(self):
        with patch("sage.modules.memory.memory_service.ChatOpenAI") as MockLLM:
            instance = AsyncMock()
            instance.ainvoke = AsyncMock(return_value=MagicMock(content="关键词：Python"))
            MockLLM.return_value = instance
            kw = await ms_mod._extract_keyword_with_llm("user likes Python programming", "preference")
            assert kw == "Python"

    @pytest.mark.asyncio
    async def test_extract_keyword_truncates_long(self):
        with patch("sage.modules.memory.memory_service.ChatOpenAI") as MockLLM:
            instance = AsyncMock()
            instance.ainvoke = AsyncMock(return_value=MagicMock(content="abcdefghij"))
            MockLLM.return_value = instance
            kw = await ms_mod._extract_keyword_with_llm("x", "fact")
            assert len(kw) <= 8

    def test_extract_keyword_simple_dict(self):
        assert ms_mod._extract_keyword_simple("user likes Python", "preference") == "Python"
        assert ms_mod._extract_keyword_simple("user is a 软件工程师", "entity") == "软件工程师"

    def test_extract_keyword_simple_strips_user_prefix(self):
        # "用户喜欢" prefix is stripped before truncation. The remaining
        # "古琴练习" doesn't hit any keyword in the dict, so the prefix-strip
        # branch runs.
        assert ms_mod._extract_keyword_simple("用户喜欢古琴练习", "preference") == "古琴练习"
