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


class TestDeleteCleansVectorRow:
    """``MemoryService.delete`` must also clear ``store_vectors`` so the
    embedding index doesn't return a dead key on cosine queries.

    The P0 fix swapped the side-channel psycopg connection for the shared
    pool, and stopped swallowing the vector cleanup. These tests pin both
    behaviours.
    """

    @pytest.mark.asyncio
    async def test_delete_clears_store_vectors_row(self):
        conn = AsyncMock()
        conn.execute = AsyncMock()
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=conn)
        cm.__aexit__ = AsyncMock(return_value=None)
        pool = MagicMock()
        pool.connection = MagicMock(return_value=cm)

        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool), \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.adelete = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.delete("k-1", principal=Principal.user("u-1"))

        # adelete first (kv is authoritative), then vector cleanup.
        assert store.adelete.await_args.args == (("memories", "user", "u-1"), "k-1")
        assert conn.execute.await_args.args == (
            "DELETE FROM store_vectors WHERE key = %s",
            ("k-1",),
        )

    @pytest.mark.asyncio
    async def test_delete_succeeds_when_vector_table_missing(self):
        """If ``store_vectors`` doesn't exist (embedding indexing off), the
        kv row is still the authoritative state and we tolerate the
        exception. The legacy ``_delete_vector`` helper swallowed this
        silently; here we check the service-level contract didn't change
        the audit row.
        """
        conn = AsyncMock()
        conn.execute = AsyncMock(side_effect=Exception("relation does not exist"))
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=conn)
        cm.__aexit__ = AsyncMock(return_value=None)
        pool = MagicMock()
        pool.connection = MagicMock(return_value=cm)

        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool), \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.adelete = AsyncMock()
            gs.return_value = store
            # Must NOT raise.
            await ms_mod.memory_service.delete("k-1", principal=Principal.user("u-1"))

        # Audit row still written.
        kwargs = audit.log_event.await_args.kwargs
        assert kwargs["action"] == "memory.delete"
        assert kwargs["resource_id"] == "k-1"


class TestUpdate:
    @pytest.mark.asyncio
    async def test_update_persists_content_and_refreshes_keyword(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service._extract_keyword_with_llm",
                   new=AsyncMock(return_value="新关键词")), \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            existing = _make_store_item("k-1", {
                "content": "old", "type": "preference",
                "keyword": "old-kw", "confidence": 0.5,
                "entities": ["e1"], "metadata": {"source": "chat"},
                "created_at": "2026-01-01T00:00:00",
                "updated_at": "2026-01-01T00:00:00",
            })
            # aget is called twice: once pre-update, once post-update
            refreshed = _make_store_item("k-1", {
                "content": "new", "type": "preference",
                "keyword": "新关键词", "confidence": 0.7,
                "entities": ["e1", "e2"], "metadata": {"source": "chat"},
                "created_at": "2026-01-01T00:00:00",
                "updated_at": "2026-06-14T10:00:00",
            })
            store.aget = AsyncMock(side_effect=[existing, refreshed])
            store.aput = AsyncMock()
            gs.return_value = store

            result = await ms_mod.memory_service.update(
                "k-1", principal=Principal.user("u-1"),
                content="new", confidence=0.7, entities=["e1", "e2"],
            )

        assert result is not None
        assert result.content == "new"
        assert result.keyword == "新关键词"
        assert result.confidence == 0.7
        # The aput payload should have re-extracted keyword + bumped updated_at
        aput_call = store.aput.await_args
        payload = aput_call.args[2]
        assert payload["content"] == "new"
        assert payload["keyword"] == "新关键词"
        assert payload["confidence"] == 0.7
        assert payload["entities"] == ["e1", "e2"]
        assert "updated_at" in payload and payload["updated_at"] >= "2026-06-14"
        # Audit lists only the changed fields.
        kwargs = audit.log_event.await_args.kwargs
        assert kwargs["action"] == "memory.update"
        assert sorted(kwargs["details"]["fields"]) == ["confidence", "content", "entities"]

    @pytest.mark.asyncio
    async def test_update_returns_none_for_missing_key(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service._extract_keyword_with_llm",
                   new=AsyncMock(return_value="kw")), \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(return_value=None)
            store.aput = AsyncMock()
            gs.return_value = store

            result = await ms_mod.memory_service.update(
                "missing", principal=Principal.user("u-1"), content="x"
            )
        assert result is None
        store.aput.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_update_with_no_actual_change_is_a_noop(self):
        """If the request is identical to the stored value, no aput + no
        audit row — the dedup avoids a useless re-embed cycle."""
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service._extract_keyword_with_llm",
                   new=AsyncMock(return_value="kw")), \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            existing = _make_store_item("k-1", {
                "content": "same", "type": "fact",
                "keyword": "kw", "confidence": 0.8,
                "entities": ["e1"], "metadata": {"source": "web"},
                "created_at": "2026-01-01T00:00:00",
                "updated_at": "2026-01-01T00:00:00",
            })
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store

            result = await ms_mod.memory_service.update(
                "k-1", principal=Principal.user("u-1"),
                content="same", confidence=0.8, entities=["e1"],
                metadata={"source": "web"},
            )

        assert result is not None
        store.aput.assert_not_awaited()
        audit.log_event.assert_not_awaited()


class TestListPaginated:
    @pytest.mark.asyncio
    async def test_pagination_slices_after_filters(self):
        items = [
            _make_store_item(f"k-{i}", {
                "content": f"c{i}", "type": "preference" if i % 2 == 0 else "fact",
                "confidence": 0.5 + (i % 5) * 0.1,
                "metadata": {"source": "chat" if i % 3 else "web"},
                "created_at": f"2026-01-{i+1:02d}T00:00:00",
            })
            for i in range(20)
        ]
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store

            records, total = await ms_mod.memory_service.list_paginated(
                principal=Principal.user("u-1"),
                memory_type="preference", page=2, page_size=3,
            )

        # 20 items, half are preference → total 10
        assert total == 10
        # Page 2 of size 3 → items 4..6 of the filtered (preference) list
        assert len(records) == 3
        assert all(r.type == "preference" for r in records)

    @pytest.mark.asyncio
    async def test_min_confidence_narrows_results(self):
        items = [
            _make_store_item("a", {"type": "fact", "confidence": 0.3,
                                   "metadata": {}, "created_at": "2026-01-01"}),
            _make_store_item("b", {"type": "fact", "confidence": 0.8,
                                   "metadata": {}, "created_at": "2026-01-01"}),
            _make_store_item("c", {"type": "fact", "confidence": 0.95,
                                   "metadata": {}, "created_at": "2026-01-01"}),
        ]
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store

            records, total = await ms_mod.memory_service.list_paginated(
                principal=Principal.user("u-1"), min_confidence=0.7,
            )

        assert total == 2
        assert {r.key for r in records} == {"b", "c"}

    @pytest.mark.asyncio
    async def test_source_filter_reads_metadata_source(self):
        items = [
            _make_store_item("a", {"type": "fact", "confidence": 0.9,
                                   "metadata": {"source": "chat"}, "created_at": "2026-01-01"}),
            _make_store_item("b", {"type": "fact", "confidence": 0.9,
                                   "metadata": {"source": "mcp"}, "created_at": "2026-01-01"}),
            _make_store_item("c", {"type": "fact", "confidence": 0.9,
                                   "metadata": {}, "created_at": "2026-01-01"}),  # no source
        ]
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store

            records, total = await ms_mod.memory_service.list_paginated(
                principal=Principal.user("u-1"), source="mcp",
            )

        assert total == 1
        assert records[0].key == "b"

    @pytest.mark.asyncio
    async def test_query_passes_to_asearch(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=[
                _make_store_item("k", {"type": "fact", "confidence": 0.9,
                                       "metadata": {}, "created_at": "2026-01-01"}),
            ])
            gs.return_value = store

            await ms_mod.memory_service.list_paginated(
                principal=Principal.user("u-1"), query="Python", page=1, page_size=10,
            )

        kwargs = store.asearch.await_args.kwargs
        assert kwargs == {"query": "Python", "limit": 200}


class TestStats:
    @pytest.mark.asyncio
    async def test_stats_buckets_by_type_and_source(self):
        items = [
            _make_store_item("a", {"type": "preference", "confidence": 0.9,
                                   "metadata": {"source": "chat"},
                                   "created_at": "2026-01-01T00:00:00"}),
            _make_store_item("b", {"type": "fact", "confidence": 0.9,
                                   "metadata": {"source": "mcp"},
                                   "created_at": "2026-02-01T00:00:00"}),
            _make_store_item("c", {"type": "fact", "confidence": 0.9,
                                   "metadata": {},  # no source → 'unknown'
                                   "created_at": "2026-03-01T00:00:00"}),
        ]
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit", new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store

            data = await ms_mod.memory_service.stats(principal=Principal.user("u-1"))

        assert data["total"] == 3
        assert data["types"] == {"preference": 1, "fact": 2}
        assert data["sources"] == {"chat": 1, "mcp": 1, "unknown": 1}
        assert data["oldest"] == "2026-01-01T00:00:00"
        assert data["newest"] == "2026-03-01T00:00:00"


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
