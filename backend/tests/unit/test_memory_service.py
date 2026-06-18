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
            # rc.2 渐进 over-fetch:第一次 limit*2 兜底,以应对 lazy-only
            # 模型下未触达过期记忆混入 top-K 的情况。
            assert call.kwargs == {"query": "q", "limit": 6}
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
        # SQL 带 prefix 约束,避免跨 namespace 误删(store_vectors PK 是
        # ``(prefix, key, field_name)``)。
        assert store.adelete.await_args.args == (("memories", "user", "u-1"), "k-1")
        assert conn.execute.await_args.args == (
            "DELETE FROM store_vectors WHERE prefix = %s AND key = %s",
            ("memories.user.u-1", "k-1"),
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


# =============================================================================
# rc.2 lifecycle helpers — see plans/misty-mapping-star.md Phase 2
# =============================================================================


def _mock_pool_with_conn():
    """Return (pool_mock, conn_mock) with the standard async-context-manager
    pattern that ``async with pool.connection() as conn:`` expects."""
    conn = AsyncMock()
    conn.execute = AsyncMock()
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=conn)
    cm.__aexit__ = AsyncMock(return_value=None)
    pool_mock = MagicMock()
    pool_mock.connection = MagicMock(return_value=cm)
    return pool_mock, conn


class TestPutMetadataOnly:
    """Invariant #2: forget/pin/unpin/complete must NOT depend on embedding
    service. ``_put_metadata_only`` uses ``aput(index=False)`` to skip re-embed.
    """

    @pytest.mark.asyncio
    async def test_uses_index_false(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs:
            store = AsyncMock()
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service._put_metadata_only(
                ("memories", "user", "u-1"), "k-1", {"content": "x"}
            )
        # index=False must be passed so langgraph skips embedding service call
        kwargs = store.aput.await_args.kwargs
        assert kwargs.get("index") is False

    @pytest.mark.asyncio
    async def test_put_with_index_default(self):
        """``_put_with_index`` lets langgraph re-embed (index=None default)."""
        with patch("sage.modules.memory.memory_service.get_store") as gs:
            store = AsyncMock()
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service._put_with_index(
                ("memories", "user", "u-1"), "k-1", {"content": "x"}
            )
        # Either index not passed, or passed as None — both mean re-embed
        kwargs = store.aput.await_args.kwargs
        assert kwargs.get("index", None) is None


class TestDeleteVector:
    """Invariant #1: vector cleanup must be strict on (prefix, key) so cross-
    namespace same-key (legitimately possible per ``store_vectors`` PK shape)
    can never be wiped accidentally.
    """

    @pytest.mark.asyncio
    async def test_strict_prefix_and_key(self):
        pool_mock, conn = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.pool", pool_mock):
            ok = await ms_mod.memory_service._delete_vector(
                ("memories", "user", "u-1"), "k-1"
            )
        assert ok is True
        # Both prefix AND key in the WHERE clause; prefix encoded with '.'
        sql, params = conn.execute.await_args.args
        assert "prefix = %s" in sql and "key = %s" in sql
        assert params == ("memories.user.u-1", "k-1")

    @pytest.mark.asyncio
    async def test_returns_false_on_failure(self):
        pool_mock, conn = _mock_pool_with_conn()
        conn.execute.side_effect = Exception("vector db down")
        with patch("sage.modules.memory.memory_service.pool", pool_mock):
            ok = await ms_mod.memory_service._delete_vector(
                ("memories", "user", "u-1"), "k-1"
            )
        # Must not raise; returns False so callers can decide
        assert ok is False


class TestTransitionToForgotten:
    """The ``audit_trigger`` field must show up in details so we can
    distinguish lazy-check transitions from manual/goal/unpin paths."""

    @pytest.mark.asyncio
    async def test_writes_lifecycle_and_audit(self):
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.aput = AsyncMock()
            gs.return_value = store
            ns = ("memories", "user", "u-1")
            await ms_mod.memory_service._transition_to_forgotten(
                ns, "k-1",
                {"content": "x", "lifecycle": "active"},
                "ttl_expired",
                Principal.user("u-1"),
            )
        # aput called with lifecycle=forgotten, index=False, full lifecycle stamps
        payload = store.aput.await_args.args[2]
        assert payload["lifecycle"] == "forgotten"
        assert payload["forgotten_reason"] == "ttl_expired"
        assert payload["forgotten_at"]
        assert payload["updated_at"]
        assert store.aput.await_args.kwargs["index"] is False
        # Audit
        kwargs = audit.log_event.await_args.kwargs
        assert kwargs["action"] == "memory.forget"
        assert kwargs["details"] == {"reason": "ttl_expired", "trigger": "lazy_check"}

    @pytest.mark.asyncio
    async def test_custom_audit_trigger(self):
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service._transition_to_forgotten(
                ("memories", "user", "u-1"), "k-1",
                {"content": "x", "lifecycle": "active"},
                "goal_completed",
                Principal.user("u-1"),
                audit_trigger="goal_completed",
            )
        kwargs = audit.log_event.await_args.kwargs
        assert kwargs["details"]["trigger"] == "goal_completed"


class TestGetActive:
    """``get_active`` must lazy-transition expired TTL on read, return None
    for forgotten records, and never leak forgotten state."""

    @pytest.mark.asyncio
    async def test_returns_none_for_missing(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=None)
            gs.return_value = store
            result = await ms_mod.memory_service.get_active(
                "missing", principal=Principal.user("u-1")
            )
        assert result is None

    @pytest.mark.asyncio
    async def test_returns_none_for_already_forgotten_and_cleans_orphan_vector(self):
        """A forgotten record must NOT leak through get_active. Also triggers
        best-effort vector cleanup (invariant #1 self-healing)."""
        pool_mock, conn = _mock_pool_with_conn()
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forgotten_at": "2026-06-17T10:00:00+00:00",
            "forgotten_reason": "manual",
            "created_at": "2026-01-01T00:00:00",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock):
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            gs.return_value = store
            result = await ms_mod.memory_service.get_active(
                "k-1", principal=Principal.user("u-1")
            )
        assert result is None
        # Orphan vector cleanup ran
        sql, params = conn.execute.await_args.args
        assert "DELETE FROM store_vectors" in sql
        assert params == ("memories.user.u-1", "k-1")

    @pytest.mark.asyncio
    async def test_lazy_transitions_expired_ttl(self):
        """Active record with expired TTL → transition to forgotten, return None."""
        pool_mock, _ = _mock_pool_with_conn()
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
            "created_at": "2019-01-01T00:00:00",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store
            result = await ms_mod.memory_service.get_active(
                "k-1", principal=Principal.user("u-1")
            )
        # Returned None (forgotten not leaked)
        assert result is None
        # transition happened: aput called with lifecycle=forgotten
        payload = store.aput.await_args.args[2]
        assert payload["lifecycle"] == "forgotten"
        assert payload["forgotten_reason"] == "ttl_expired"
        # Audit logged
        kwargs = audit.log_event.await_args.kwargs
        assert kwargs["action"] == "memory.forget"
        assert kwargs["details"]["trigger"] == "lazy_check"

    @pytest.mark.asyncio
    async def test_returns_active_record_unchanged(self):
        """Non-expired active record → returned as-is, no transition."""
        existing = _make_store_item("k-1", {
            "content": "fresh", "type": "fact",
            "lifecycle": "active",
            "confidence": 0.9,
            "created_at": "2026-06-15T00:00:00+00:00",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store
            result = await ms_mod.memory_service.get_active(
                "k-1", principal=Principal.user("u-1")
            )
        assert result is not None
        assert result.content == "fresh"
        # No write happened
        store.aput.assert_not_awaited()


class TestGetRaw:
    """get_raw must return the raw item without triggering the state machine
    or writing audit. Internal use only (revive/forget/pin/complete need to
    read the raw state before deciding what to do)."""

    @pytest.mark.asyncio
    async def test_returns_expired_active_without_transition(self):
        """A would-be-expired active record must come back as-is — otherwise
        revive of an expired-but-not-yet-transitioned record would see None."""
        existing = _make_store_item("k-1", {
            "content": "x",
            "lifecycle": "active",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store
            item = await ms_mod.memory_service.get_raw(
                "k-1", principal=Principal.user("u-1")
            )
        assert item is existing
        # No state machine, no audit
        store.aput.assert_not_awaited()
        audit.log_event.assert_not_awaited()


class TestGetDetail:
    """get_detail powers the REST detail drawer: include_forgotten=True
    returns forgotten records, =False matches get_active behaviour."""

    @pytest.mark.asyncio
    async def test_include_forgotten_false_acts_like_get_active(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forgotten_at": "2026-06-17T10:00:00+00:00",
        })
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock):
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            gs.return_value = store
            result = await ms_mod.memory_service.get_detail(
                "k-1", principal=Principal.user("u-1"), include_forgotten=False
            )
        assert result is None

    @pytest.mark.asyncio
    async def test_include_forgotten_true_returns_forgotten_record(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forgotten_at": "2026-06-17T10:00:00+00:00",
            "forgotten_reason": "manual",
            "created_at": "2026-01-01T00:00:00",
        })
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock):
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            gs.return_value = store
            result = await ms_mod.memory_service.get_detail(
                "k-1", principal=Principal.user("u-1"), include_forgotten=True
            )
        assert result is not None
        assert result.content == "x"

    @pytest.mark.asyncio
    async def test_active_but_expired_with_include_returns_post_transition(self):
        """Active+expired + include_forgotten → transition first, then re-read,
        return the new forgotten record. Two aget calls expected."""
        before = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
            "created_at": "2019-01-01T00:00:00",
        })
        after = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forgotten_reason": "ttl_expired",
            "forgotten_at": "2026-06-17T10:00:00+00:00",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
            "created_at": "2019-01-01T00:00:00",
        })
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[before, after])
            store.aput = AsyncMock()
            gs.return_value = store
            result = await ms_mod.memory_service.get_detail(
                "k-1", principal=Principal.user("u-1"), include_forgotten=True
            )
        # Two reads (pre-transition + post-transition re-read)
        assert store.aget.await_count == 2
        # Returned the forgotten state (not None)
        assert result is not None
        assert result.lifecycle == "forgotten" if hasattr(result, "lifecycle") else True


# =============================================================================
# rc.2 read-path lifecycle filtering — Phase 3
# =============================================================================


class TestSearchLifecycleFiltering:
    """search 必须满足 invariant #1:forgotten 不漏出 + lazy transition + orphan 自愈。"""

    @pytest.mark.asyncio
    async def test_forgotten_records_filtered_out(self):
        """混入 forgotten 候选 → is_active 滤掉,触发 orphan vector 重清。"""
        items = [
            _make_store_item("k-active", {"content": "fresh", "type": "fact",
                                          "lifecycle": "active",
                                          "confidence": 0.9,
                                          "created_at": "2026-06-15T00:00:00+00:00"}),
            _make_store_item("k-forgotten", {"content": "old", "type": "fact",
                                             "lifecycle": "forgotten",
                                             "forgotten_at": "2026-06-01T00:00:00+00:00",
                                             "created_at": "2026-01-01T00:00:00"}),
        ]
        pool_mock, conn = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store
            results = await ms_mod.memory_service.search(
                "q", principal=Principal.user("u-1"), limit=5
            )
        # Only active record returned (invariant #1)
        assert len(results) == 1
        assert results[0].key == "k-active"
        # Orphan vector cleanup ran for the forgotten candidate
        sql, params = conn.execute.await_args.args
        assert "DELETE FROM store_vectors" in sql
        assert params == ("memories.user.u-1", "k-forgotten")

    @pytest.mark.asyncio
    async def test_expired_ttl_lazy_transitions(self):
        """Active record with expired TTL in candidates → transitions immediately,
        result excludes it, audit row written with trigger=lazy_check."""
        items = [
            _make_store_item("k-expired", {
                "content": "stale", "type": "fact",
                "lifecycle": "active",
                "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
                "created_at": "2019-01-01T00:00:00",
            }),
            _make_store_item("k-ok", {
                "content": "fresh", "type": "fact",
                "lifecycle": "active",
                "confidence": 0.9,
                "created_at": "2026-06-15T00:00:00+00:00",
            }),
        ]
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            store.aput = AsyncMock()
            gs.return_value = store
            results = await ms_mod.memory_service.search(
                "q", principal=Principal.user("u-1"), limit=5
            )
        # k-expired transitioned to forgotten, only k-ok in result
        keys = [r.key for r in results]
        assert keys == ["k-ok"]
        # transition happened (aput called once with lifecycle=forgotten)
        payloads = [c.args[2] for c in store.aput.await_args_list]
        forgotten_writes = [p for p in payloads if p.get("lifecycle") == "forgotten"]
        assert len(forgotten_writes) == 1
        assert forgotten_writes[0]["forgotten_reason"] == "ttl_expired"
        # Audit: 1 memory.forget(trigger=lazy_check) + 1 memory.read
        forget_calls = [c for c in audit.log_event.await_args_list
                        if c.kwargs.get("action") == "memory.forget"]
        assert len(forget_calls) == 1
        assert forget_calls[0].kwargs["details"]["trigger"] == "lazy_check"

    @pytest.mark.asyncio
    async def test_progressive_overfetch_when_top_k_polluted(self):
        """如果第一轮拉的 top-K 全是 forgotten,search 应该翻倍再拉一轮。"""
        first_round = [
            _make_store_item(f"forgotten-{i}", {"content": "x", "type": "fact",
                                                 "lifecycle": "forgotten",
                                                 "created_at": "2026-01-01"})
            for i in range(4)  # limit*2=4 全是 forgotten
        ]
        second_round = first_round + [
            _make_store_item("active-1", {"content": "y", "type": "fact",
                                           "lifecycle": "active",
                                           "confidence": 0.9,
                                           "created_at": "2026-06-15T00:00:00+00:00"}),
        ]
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            # asearch 被调多次:第一次 limit=4 全是 forgotten,第二次 limit=8
            # 才包含 active
            store.asearch = AsyncMock(side_effect=[first_round, second_round])
            gs.return_value = store
            results = await ms_mod.memory_service.search(
                "q", principal=Principal.user("u-1"), limit=2
            )
        # Found the active record after over-fetching
        assert len(results) == 1
        assert results[0].key == "active-1"
        # 至少调了两轮 asearch(limit=4 → 8)
        assert store.asearch.await_count >= 2
        limits = [c.kwargs["limit"] for c in store.asearch.await_args_list]
        assert limits[0] == 4 and limits[1] == 8

    @pytest.mark.asyncio
    async def test_audit_count_matches_active_results(self):
        """audit_events.details['result_count'] 反映 active 数,不含 forgotten。"""
        items = [
            _make_store_item("k-a", {"content": "x", "type": "fact",
                                     "lifecycle": "active",
                                     "confidence": 0.9, "created_at": "2026-06-15"}),
            _make_store_item("k-f", {"content": "y", "type": "fact",
                                     "lifecycle": "forgotten",
                                     "created_at": "2026-01-01"}),
        ]
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store
            await ms_mod.memory_service.search(
                "q", principal=Principal.user("u-1"), limit=5
            )
        read_calls = [c for c in audit.log_event.await_args_list
                      if c.kwargs.get("action") == "memory.read"]
        assert len(read_calls) == 1
        assert read_calls[0].kwargs["details"]["result_count"] == 1


class TestListLifecycleFiltering:
    """list 与 search 共享过滤逻辑,但不做 over-fetch(默认 limit=100 足够)。"""

    @pytest.mark.asyncio
    async def test_filters_forgotten_and_expired(self):
        items = [
            _make_store_item("k-active", {"content": "x", "type": "fact",
                                          "lifecycle": "active",
                                          "confidence": 0.9, "created_at": "2026-06-15"}),
            _make_store_item("k-forgotten", {"content": "y", "type": "fact",
                                             "lifecycle": "forgotten",
                                             "created_at": "2026-01-01"}),
            _make_store_item("k-expired", {
                "content": "z", "type": "fact",
                "lifecycle": "active",
                "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
                "created_at": "2019-01-01",
            }),
        ]
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            store.aput = AsyncMock()
            gs.return_value = store
            results = await ms_mod.memory_service.list(principal=Principal.user("u-1"))
        # Only k-active survives;k-expired transitions, k-forgotten filtered
        assert [r.key for r in results] == ["k-active"]


class TestListPaginatedLifecycle:
    """list_paginated 的新 lifecycle 参数 + 语义搜索退化。"""

    @pytest.mark.asyncio
    async def test_default_active_filters_forgotten(self):
        items = [
            _make_store_item("k-a", {"content": "x", "type": "fact",
                                     "lifecycle": "active",
                                     "confidence": 0.9,
                                     "metadata": {}, "created_at": "2026-06-15"}),
            _make_store_item("k-f", {"content": "y", "type": "fact",
                                     "lifecycle": "forgotten",
                                     "metadata": {}, "created_at": "2026-01-01"}),
        ]
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store
            records, total = await ms_mod.memory_service.list_paginated(
                principal=Principal.user("u-1")
            )
        # Default lifecycle='active' → only k-a
        assert total == 1
        assert records[0].key == "k-a"

    @pytest.mark.asyncio
    async def test_lifecycle_forgotten_returns_only_forgotten(self):
        items = [
            _make_store_item("k-a", {"content": "x", "type": "fact",
                                     "lifecycle": "active",
                                     "metadata": {}, "created_at": "2026-06-15"}),
            _make_store_item("k-f", {"content": "y", "type": "fact",
                                     "lifecycle": "forgotten",
                                     "metadata": {}, "created_at": "2026-01-01"}),
        ]
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store
            records, total = await ms_mod.memory_service.list_paginated(
                principal=Principal.user("u-1"), lifecycle="forgotten"
            )
        assert total == 1
        assert records[0].key == "k-f"

    @pytest.mark.asyncio
    async def test_lifecycle_all_returns_both(self):
        items = [
            _make_store_item("k-a", {"content": "x", "type": "fact",
                                     "lifecycle": "active",
                                     "metadata": {}, "created_at": "2026-06-15"}),
            _make_store_item("k-f", {"content": "y", "type": "fact",
                                     "lifecycle": "forgotten",
                                     "metadata": {}, "created_at": "2026-01-01"}),
        ]
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store
            records, total = await ms_mod.memory_service.list_paginated(
                principal=Principal.user("u-1"), lifecycle="all"
            )
        assert total == 2

    @pytest.mark.asyncio
    async def test_query_in_active_uses_semantic_search(self):
        """lifecycle='active' + query → store.asearch(query=...)。"""
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=[])
            gs.return_value = store
            await ms_mod.memory_service.list_paginated(
                principal=Principal.user("u-1"),
                query="Python",
                lifecycle="active",
            )
        # query forwarded to asearch (semantic mode)
        assert store.asearch.await_args.kwargs.get("query") == "Python"
        # Audit details record semantic mode
        kwargs = audit.log_event.await_args.kwargs
        assert kwargs["details"]["filter_query_mode"] == "semantic"

    @pytest.mark.asyncio
    async def test_query_in_forgotten_degrades_to_substring(self):
        """lifecycle='forgotten' + query → asearch 不传 query,Python 端子串匹配。"""
        items = [
            _make_store_item("k-1", {"content": "Python is great", "type": "fact",
                                     "lifecycle": "forgotten",
                                     "metadata": {}, "created_at": "2026-01-01"}),
            _make_store_item("k-2", {"content": "Java is fine", "type": "fact",
                                     "lifecycle": "forgotten",
                                     "metadata": {}, "created_at": "2026-01-01"}),
        ]
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store
            records, total = await ms_mod.memory_service.list_paginated(
                principal=Principal.user("u-1"),
                query="Python",
                lifecycle="forgotten",
            )
        # asearch was called WITHOUT query parameter (full scan)
        assert "query" not in store.asearch.await_args.kwargs
        # Python-side substring: only k-1 matches
        assert total == 1
        assert records[0].key == "k-1"
        # Audit details record substring mode
        kwargs = audit.log_event.await_args.kwargs
        assert kwargs["details"]["filter_query_mode"] == "substring"


class TestStatsLifecycle:
    """stats 必须区分 active vs forgotten,types/sources 仅统计 active。"""

    @pytest.mark.asyncio
    async def test_active_forgotten_pinned_breakdown(self):
        items = [
            _make_store_item("k1", {"type": "fact", "lifecycle": "active",
                                    "is_pinned": True, "confidence": 0.9,
                                    "metadata": {"source": "chat"},
                                    "created_at": "2026-01-01"}),
            _make_store_item("k2", {"type": "preference", "lifecycle": "active",
                                    "confidence": 0.9,
                                    "metadata": {"source": "web"},
                                    "created_at": "2026-02-01"}),
            _make_store_item("k3", {"type": "fact", "lifecycle": "forgotten",
                                    "metadata": {"source": "mcp"},
                                    "created_at": "2025-01-01"}),
        ]
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store
            data = await ms_mod.memory_service.stats(principal=Principal.user("u-1"))
        assert data["total"] == 3
        assert data["active_total"] == 2
        assert data["forgotten_total"] == 1
        assert data["pinned_count"] == 1
        # types/sources 仅统计 active(k3 forgotten 不进)
        assert data["types"] == {"fact": 1, "preference": 1}
        assert data["sources"] == {"chat": 1, "web": 1}

    @pytest.mark.asyncio
    async def test_lazy_transitions_expired_during_stats(self):
        """stats 全量扫描时,active 但已过期的记忆应该被 transition。"""
        items = [
            _make_store_item("k-expired", {
                "type": "fact", "lifecycle": "active",
                "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
                "metadata": {}, "created_at": "2019-01-01",
            }),
        ]
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            store.aput = AsyncMock()
            gs.return_value = store
            data = await ms_mod.memory_service.stats(principal=Principal.user("u-1"))
        # k-expired transitioned + counted as forgotten
        assert data["active_total"] == 0
        assert data["forgotten_total"] == 1
        # Forget audit emitted
        forget_calls = [c for c in audit.log_event.await_args_list
                        if c.kwargs.get("action") == "memory.forget"]
        assert len(forget_calls) == 1


# =============================================================================
# rc.2 write-path state machine — Phase 4
# =============================================================================


class TestSaveWithForgetPolicy:
    """save 接受 forget_policy dict;schema invariant 拦截不一致。"""

    @pytest.mark.asyncio
    async def test_save_with_ttl_policy(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service._extract_keyword_with_llm",
                   new=AsyncMock(return_value="kw")), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.save(
                "x", principal=Principal.user("u-1"),
                forget_policy={"kind": "ttl", "expires_at": "2030-01-01T00:00:00+00:00"},
            )
        payload = store.aput.await_args.args[2]
        assert payload["forget_policy"] == {
            "kind": "ttl", "expires_at": "2030-01-01T00:00:00+00:00",
        }
        # Audit captures policy kind
        kwargs = audit.log_event.await_args.kwargs
        assert kwargs["details"]["has_forget_policy"] is True
        assert kwargs["details"]["policy_kind"] == "ttl"

    @pytest.mark.asyncio
    async def test_save_goal_type_with_goal_policy(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service._extract_keyword_with_llm",
                   new=AsyncMock(return_value="kw")), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.save(
                "买牛奶", principal=Principal.user("u-1"),
                memory_type="goal",
                forget_policy={"kind": "goal", "goal_description": "买完",
                               "completed": False, "max_age_days": 30},
            )
        payload = store.aput.await_args.args[2]
        assert payload["type"] == "goal"
        assert payload["forget_policy"]["kind"] == "goal"

    @pytest.mark.asyncio
    async def test_save_goal_type_without_goal_policy_rejects(self):
        """schema invariant:type='goal' 必须配 ForgetPolicyGoal,save 直接抛。"""
        from pydantic import ValidationError
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service._extract_keyword_with_llm",
                   new=AsyncMock(return_value="kw")), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aput = AsyncMock()
            gs.return_value = store
            with pytest.raises(ValidationError, match="ForgetPolicyGoal"):
                await ms_mod.memory_service.save(
                    "x", principal=Principal.user("u-1"),
                    memory_type="goal",
                )
        # store.aput 不应该被调用,因为 schema 校验在 aput 之前
        store.aput.assert_not_awaited()


class TestForget:
    """手动 forget(可恢复)与 delete(不可恢复)语义对比。"""

    @pytest.mark.asyncio
    async def test_forget_active_transitions_with_manual_trigger(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active",
            "created_at": "2026-01-01",
        })
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store
            ok = await ms_mod.memory_service.forget(
                "k-1", principal=Principal.user("u-1"),
            )
        assert ok is True
        # transition aput
        payload = store.aput.await_args.args[2]
        assert payload["lifecycle"] == "forgotten"
        assert payload["forgotten_reason"] == "manual"
        # audit trigger='manual'
        forget_calls = [c for c in audit.log_event.await_args_list
                        if c.kwargs.get("action") == "memory.forget"]
        assert forget_calls[0].kwargs["details"]["trigger"] == "manual"

    @pytest.mark.asyncio
    async def test_forget_already_forgotten_returns_false(self):
        """已 forgotten 的记忆,forget 是 no-op。"""
        existing = _make_store_item("k-1", {
            "content": "x", "lifecycle": "forgotten",
            "forgotten_reason": "ttl_expired",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store
            ok = await ms_mod.memory_service.forget(
                "k-1", principal=Principal.user("u-1"),
            )
        assert ok is False
        store.aput.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_forget_missing_returns_false(self):
        with patch("sage.modules.memory.memory_service.get_store") as gs:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=None)
            gs.return_value = store
            ok = await ms_mod.memory_service.forget(
                "missing", principal=Principal.user("u-1"),
            )
        assert ok is False

    @pytest.mark.asyncio
    async def test_forget_with_superseded_records_pointer(self):
        existing = _make_store_item("k-1", {
            "content": "old", "type": "fact",
            "lifecycle": "active", "created_at": "2026-01-01",
        })
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.forget(
                "k-1", principal=Principal.user("u-1"),
                reason="superseded", superseded_by="k-new",
            )
        payload = store.aput.await_args.args[2]
        assert payload["forgotten_reason"] == "superseded"
        assert payload["superseded_by"] == "k-new"


class TestRevive:
    """invariant #3:revive 后必须能稳定停留 active 一段时间。"""

    @pytest.mark.asyncio
    async def test_revive_no_policy_just_flips_lifecycle(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forgotten_reason": "manual",
            "created_at": "2026-01-01",
        })
        revived = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active",
            "created_at": "2026-01-01",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, revived])
            store.aput = AsyncMock()
            gs.return_value = store
            result = await ms_mod.memory_service.revive(
                "k-1", principal=Principal.user("u-1"),
            )
        assert result is not None
        # Re-embed required (no index=False)
        kwargs = store.aput.await_args.kwargs
        assert kwargs.get("index", None) is None
        payload = store.aput.await_args.args[2]
        assert payload["lifecycle"] == "active"
        assert payload["forgotten_at"] is None
        assert payload["forgotten_reason"] is None
        assert payload["revived_at"] is not None

    @pytest.mark.asyncio
    async def test_revive_ttl_without_args_raises(self):
        """invariant #3 关键:TTL forgotten 不传任何参数 → ValueError。
        否则 revive 完下次读会立刻又 forgotten。"""
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forgotten_reason": "ttl_expired",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
            "created_at": "2019-01-01",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store
            with pytest.raises(ValueError, match="TTL forgotten"):
                await ms_mod.memory_service.revive(
                    "k-1", principal=Principal.user("u-1"),
                )

    @pytest.mark.asyncio
    async def test_revive_ttl_with_new_expires_at(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forgotten_reason": "ttl_expired",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
            "created_at": "2019-01-01",
        })
        revived = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active",
            "forget_policy": {"kind": "ttl", "expires_at": "2030-01-01T00:00:00+00:00"},
            "created_at": "2019-01-01",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, revived])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.revive(
                "k-1", principal=Principal.user("u-1"),
                new_expires_at="2030-01-01T00:00:00+00:00",
            )
        payload = store.aput.await_args.args[2]
        assert payload["forget_policy"]["expires_at"] == "2030-01-01T00:00:00+00:00"
        assert payload["lifecycle"] == "active"

    @pytest.mark.asyncio
    async def test_revive_ttl_with_clear_policy(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
            "created_at": "2019-01-01",
        })
        revived = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active", "forget_policy": None,
            "created_at": "2019-01-01",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, revived])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.revive(
                "k-1", principal=Principal.user("u-1"),
                clear_policy=True,
            )
        payload = store.aput.await_args.args[2]
        assert payload["forget_policy"] is None

    @pytest.mark.asyncio
    async def test_revive_ttl_with_pin_after_revive(self):
        """invariant #3 transitive 防护:pin_after_revive 隐含 clear_policy,
        否则后续 unpin 会被残留过期 TTL 立刻再 forgotten。
        """
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
            "created_at": "2019-01-01",
        })
        revived = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active", "is_pinned": True,
            "forget_policy": None,
            "created_at": "2019-01-01",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, revived])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.revive(
                "k-1", principal=Principal.user("u-1"),
                pin_after_revive=True,
            )
        payload = store.aput.await_args.args[2]
        assert payload["is_pinned"] is True
        # pin_after_revive=True 隐含 clear_policy=True,过期 TTL 必须被清掉。
        # 否则 unpin 后会立即 ttl_expired,违反 invariant #3 的 "稳定 active" 承诺。
        assert payload["forget_policy"] is None

    @pytest.mark.asyncio
    async def test_revive_ttl_with_pin_after_revive_and_explicit_new_expires(self):
        """显式传 new_expires_at 时,以用户意图为准,不自动 clear_policy。"""
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
            "created_at": "2019-01-01",
        })
        revived = _make_store_item("k-1", existing.value)  # placeholder
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, revived])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.revive(
                "k-1", principal=Principal.user("u-1"),
                new_expires_at="2030-01-01T00:00:00+00:00",
                pin_after_revive=True,
            )
        payload = store.aput.await_args.args[2]
        assert payload["is_pinned"] is True
        # 显式新 expires_at:policy 保留并更新,不 clear
        assert payload["forget_policy"] == {
            "kind": "ttl", "expires_at": "2030-01-01T00:00:00+00:00",
        }

    @pytest.mark.asyncio
    async def test_revive_goal_resets_completed_and_refreshes_created_at(self):
        """invariant #3:goal forgotten 的 revive 必须清 completed + 刷新 created_at,
        否则 max_age 立刻再次命中。"""
        existing = _make_store_item("k-1", {
            "content": "买牛奶", "type": "goal",
            "lifecycle": "forgotten",
            "forgotten_reason": "goal_completed",
            "forget_policy": {
                "kind": "goal", "goal_description": "买完",
                "completed": True,
                "completed_at": "2026-06-15T10:00:00+00:00",
                "max_age_days": 30,
            },
            "created_at": "2026-04-01T00:00:00+00:00",  # 老 created_at
        })
        revived = _make_store_item("k-1", existing.value)  # placeholder for re-read
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, revived])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.revive(
                "k-1", principal=Principal.user("u-1"),
            )
        payload = store.aput.await_args.args[2]
        assert payload["forget_policy"]["completed"] is False
        assert payload["forget_policy"]["completed_at"] is None
        # created_at 已刷新到现在,不再是老值
        assert payload["created_at"] != "2026-04-01T00:00:00+00:00"

    @pytest.mark.asyncio
    async def test_revive_active_is_noop(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active",  # 已经是 active
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store
            result = await ms_mod.memory_service.revive(
                "k-1", principal=Principal.user("u-1"),
            )
        assert result is not None
        store.aput.assert_not_awaited()


class TestSetPinned:
    """unpin 后立即重新评估 —— 吸收 review v2 #6。"""

    @pytest.mark.asyncio
    async def test_pin_active_sets_flag(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active", "is_pinned": False,
            "created_at": "2026-06-15",
        })
        refreshed = _make_store_item("k-1", {
            **existing.value, "is_pinned": True,
        })
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, refreshed])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.set_pinned(
                "k-1", principal=Principal.user("u-1"), pinned=True
            )
        # is_pinned written via metadata-only
        kwargs = store.aput.await_args.kwargs
        assert kwargs.get("index") is False
        payload = store.aput.await_args.args[2]
        assert payload["is_pinned"] is True
        # Audit
        actions = [c.kwargs["action"] for c in audit.log_event.await_args_list]
        assert "memory.pin" in actions
        assert "memory.forget" not in actions  # 没有遗忘条件触发

    @pytest.mark.asyncio
    async def test_unpin_expired_ttl_immediately_transitions(self):
        """关键:pin 着的过期 TTL,unpin 后立刻 forgotten,不等下次读。
        审计 trigger='unpin_evaluation' 区分于 lazy_check。"""
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active", "is_pinned": True,
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
            "created_at": "2019-01-01",
        })
        # 第一次 aget(get_raw) 返 existing;
        # 第二次 aget(set_pinned 末尾的 refresh) 返 forgotten;
        post_unpin = _make_store_item("k-1", {**existing.value, "is_pinned": False})
        post_transition = _make_store_item("k-1", {
            **existing.value, "is_pinned": False,
            "lifecycle": "forgotten", "forgotten_reason": "ttl_expired",
        })
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, post_transition])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.set_pinned(
                "k-1", principal=Principal.user("u-1"), pinned=False
            )
        # 应该 aput 两次:第一次 unpin,第二次 transition
        assert store.aput.await_count == 2
        # 第二次 payload 是 forgotten
        second_payload = store.aput.await_args_list[1].args[2]
        assert second_payload["lifecycle"] == "forgotten"
        # 审计应该有 unpin + forget(trigger=unpin_evaluation)
        actions = [c.kwargs["action"] for c in audit.log_event.await_args_list]
        assert "memory.unpin" in actions
        forget_calls = [c for c in audit.log_event.await_args_list
                        if c.kwargs.get("action") == "memory.forget"]
        assert len(forget_calls) == 1
        assert forget_calls[0].kwargs["details"]["trigger"] == "unpin_evaluation"

    @pytest.mark.asyncio
    async def test_unpin_no_policy_just_unpins(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active", "is_pinned": True,
            "created_at": "2026-06-15",
        })
        refreshed = _make_store_item("k-1", {
            **existing.value, "is_pinned": False,
        })
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, refreshed])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.set_pinned(
                "k-1", principal=Principal.user("u-1"), pinned=False
            )
        # 只调一次 aput(unpin 写),没有 transition
        assert store.aput.await_count == 1
        forget_calls = [c for c in audit.log_event.await_args_list
                        if c.kwargs.get("action") == "memory.forget"]
        assert len(forget_calls) == 0


class TestMarkGoalCompleted:
    """goal completion 即时 transition + 双审计行(吸收 review v2 #4)。"""

    @pytest.mark.asyncio
    async def test_marks_completed_and_immediately_transitions(self):
        existing = _make_store_item("k-1", {
            "content": "提醒买牛奶", "type": "goal",
            "lifecycle": "active",
            "forget_policy": {"kind": "goal", "goal_description": "买完",
                              "completed": False, "max_age_days": 30},
            "created_at": "2026-06-15",
        })
        # mark_goal_completed 会调 aget 至少一次(get_raw),最后一次 refresh
        refreshed = _make_store_item("k-1", {
            **existing.value,
            "lifecycle": "forgotten",
            "forgotten_reason": "goal_completed",
            "forget_policy": {**existing.value["forget_policy"], "completed": True},
        })
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())) as audit:
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, refreshed])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.mark_goal_completed(
                "k-1", principal=Principal.user("u-1"),
            )
        # 应该写两次:一次 completed=True 中间态,一次 transition
        assert store.aput.await_count == 2
        # 第二次 payload 是 forgotten
        second_payload = store.aput.await_args_list[1].args[2]
        assert second_payload["lifecycle"] == "forgotten"
        assert second_payload["forgotten_reason"] == "goal_completed"

        # 双审计
        actions = [c.kwargs["action"] for c in audit.log_event.await_args_list]
        assert "memory.goal_completed" in actions
        assert "memory.forget" in actions
        forget_call = next(c for c in audit.log_event.await_args_list
                           if c.kwargs.get("action") == "memory.forget")
        assert forget_call.kwargs["details"]["trigger"] == "goal_completed"

    @pytest.mark.asyncio
    async def test_non_goal_type_raises(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active",
            "created_at": "2026-06-15",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            gs.return_value = store
            with pytest.raises(ValueError, match="goal 类型"):
                await ms_mod.memory_service.mark_goal_completed(
                    "k-1", principal=Principal.user("u-1"),
                )

    @pytest.mark.asyncio
    async def test_already_forgotten_is_noop(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "goal",
            "lifecycle": "forgotten",
            "forget_policy": {"kind": "goal", "goal_description": "x",
                              "completed": True, "max_age_days": 30},
            "created_at": "2026-01-01",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store
            result = await ms_mod.memory_service.mark_goal_completed(
                "k-1", principal=Principal.user("u-1"),
            )
        assert result is not None
        store.aput.assert_not_awaited()


class TestForgetIndependentOfEmbedding:
    """invariant #2:forget/pin/unpin/complete 不依赖 embedding 服务。
    通过验证 aput 总是用 index=False 来保证。"""

    @pytest.mark.asyncio
    async def test_forget_uses_index_false(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active", "created_at": "2026-01-01",
        })
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.forget(
                "k-1", principal=Principal.user("u-1"),
            )
        # 所有 aput 都必须 index=False
        for call in store.aput.await_args_list:
            assert call.kwargs.get("index") is False, (
                f"aput must use index=False, got {call.kwargs}"
            )

    @pytest.mark.asyncio
    async def test_mark_completed_uses_index_false_throughout(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "goal",
            "lifecycle": "active",
            "forget_policy": {"kind": "goal", "goal_description": "g",
                              "completed": False, "max_age_days": 30},
            "created_at": "2026-06-15",
        })
        refreshed = _make_store_item("k-1", {
            **existing.value, "lifecycle": "forgotten",
        })
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, refreshed])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.mark_goal_completed(
                "k-1", principal=Principal.user("u-1"),
            )
        # 所有 aput 都必须 index=False(intermediate + transition 两次)
        assert store.aput.await_count == 2
        for call in store.aput.await_args_list:
            assert call.kwargs.get("index") is False

    @pytest.mark.asyncio
    async def test_set_pinned_uses_index_false(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active", "is_pinned": False,
            "created_at": "2026-06-15",
        })
        refreshed = _make_store_item("k-1", {**existing.value, "is_pinned": True})
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, refreshed])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.set_pinned(
                "k-1", principal=Principal.user("u-1"), pinned=True
            )
        for call in store.aput.await_args_list:
            assert call.kwargs.get("index") is False

    @pytest.mark.asyncio
    async def test_revive_uses_index_default(self):
        """对比:revive 必须重 embed,所以 index=None(默认)。"""
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forgotten_reason": "manual",
            "created_at": "2026-01-01",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.revive(
                "k-1", principal=Principal.user("u-1"),
            )
        # revive 的 aput 必须 index=None(默认),触发 re-embed
        kwargs = store.aput.await_args.kwargs
        assert kwargs.get("index", None) is None


# =============================================================================
# Review fixes — bugs caught by code-review skill (high effort)
# =============================================================================


class TestSearchLimitBoundary:
    """Review #5: search() returned [] when limit*2 > MAX_SCAN because the
    while-condition `fetch <= MAX_SCAN` failed before the first asearch."""

    @pytest.mark.asyncio
    async def test_large_limit_does_not_return_empty(self):
        """limit=150 → fetch=300 used to skip the loop entirely. Must run."""
        items = [
            _make_store_item(f"k-{i}", {
                "content": f"c{i}", "type": "fact",
                "lifecycle": "active",
                "confidence": 0.9, "created_at": "2026-06-15T00:00:00+00:00",
            })
            for i in range(150)
        ]
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store
            results = await ms_mod.memory_service.search(
                "q", principal=Principal.user("u-1"), limit=150
            )
        # 必须返回 active 记录(过去会返回 [],已知 silent regression)
        assert len(results) == 150
        # 第一次 asearch 的 limit 应该被 cap 在 MAX_SCAN(200),不是 limit*2=300
        first_call = store.asearch.await_args_list[0]
        assert first_call.kwargs["limit"] == 200

    @pytest.mark.asyncio
    async def test_limit_at_max_scan_boundary(self):
        """limit=200(== MAX_SCAN)边界:第一次 fetch=200,跑一轮,正常返回。"""
        items = [
            _make_store_item(f"k-{i}", {
                "content": f"c{i}", "type": "fact",
                "lifecycle": "active",
                "confidence": 0.9, "created_at": "2026-06-15T00:00:00+00:00",
            })
            for i in range(200)
        ]
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store
            results = await ms_mod.memory_service.search(
                "q", principal=Principal.user("u-1"), limit=200
            )
        assert len(results) == 200


class TestReviveExpiresInDays:
    """Review #6: service.revive must accept new_expires_in_days, not just
    new_expires_at — the schema layer accepts both."""

    @pytest.mark.asyncio
    async def test_new_expires_in_days_resolves_to_iso(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forgotten_reason": "ttl_expired",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
            "created_at": "2019-01-01",
        })
        revived = _make_store_item("k-1", existing.value)
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, revived])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.revive(
                "k-1", principal=Principal.user("u-1"),
                new_expires_in_days=7,
            )
        payload = store.aput.await_args.args[2]
        # 传 new_expires_in_days 时,policy 的 expires_at 是 7 天后的 UTC ISO
        assert payload["forget_policy"]["kind"] == "ttl"
        assert payload["forget_policy"]["expires_at"] != "2020-01-01T00:00:00+00:00"
        # 解析后是未来时间
        from datetime import datetime, timezone
        expires_dt = datetime.fromisoformat(payload["forget_policy"]["expires_at"])
        assert expires_dt > datetime.now(timezone.utc)

    @pytest.mark.asyncio
    async def test_both_new_expires_args_mutex(self):
        """new_expires_at 与 new_expires_in_days 同时传 → ValueError。"""
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
            "created_at": "2019-01-01",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            gs.return_value = store
            with pytest.raises(ValueError, match="互斥"):
                await ms_mod.memory_service.revive(
                    "k-1", principal=Principal.user("u-1"),
                    new_expires_at="2030-01-01T00:00:00+00:00",
                    new_expires_in_days=7,
                )


class TestUpdateRejectsForgotten:
    """Review #3: update() on a forgotten record used to re-embed via aput
    default index=None, rebuilding the just-deleted vector row and breaking
    invariant #1 silently. Must raise instead."""

    @pytest.mark.asyncio
    async def test_update_forgotten_raises(self):
        existing = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "forgotten",
            "forgotten_reason": "manual",
            "forgotten_at": "2026-06-17T10:00:00+00:00",
            "created_at": "2026-01-01",
        })
        with patch("sage.modules.memory.memory_service.get_store") as gs:
            store = AsyncMock()
            store.aget = AsyncMock(return_value=existing)
            store.aput = AsyncMock()
            gs.return_value = store
            with pytest.raises(ValueError, match="forgotten"):
                await ms_mod.memory_service.update(
                    "k-1", principal=Principal.user("u-1"), content="new"
                )
        # 没写任何 aput,vector 行不会被重建
        store.aput.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_update_active_writes_aware_timestamp(self):
        """rc.2 fix-forward:update 写的 updated_at 必须带时区。"""
        existing = _make_store_item("k-1", {
            "content": "old", "type": "fact",
            "lifecycle": "active",
            "keyword": "kw", "confidence": 0.5,
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
        })
        refreshed = _make_store_item("k-1", {**existing.value, "content": "new"})
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service._extract_keyword_with_llm",
                   new=AsyncMock(return_value="kw")), \
             patch.object(ms_mod.memory_service, "_audit",
                          new=MagicMock(log_event=AsyncMock())):
            store = AsyncMock()
            store.aget = AsyncMock(side_effect=[existing, refreshed])
            store.aput = AsyncMock()
            gs.return_value = store
            await ms_mod.memory_service.update(
                "k-1", principal=Principal.user("u-1"), content="new"
            )
        payload = store.aput.await_args.args[2]
        # updated_at 必须带时区 —— 不再用 naive datetime.now().isoformat()
        from datetime import datetime
        dt = datetime.fromisoformat(payload["updated_at"])
        assert dt.tzinfo is not None


class TestStatsOldestNewestMixedTimezones:
    """Review #9: stats() used string min/max which orders '+' (0x2B) before
    '0' (0x30), so a tz-aware ISO sorts BEFORE a same-time naive ISO. Must
    compare datetimes."""

    @pytest.mark.asyncio
    async def test_oldest_newest_correct_when_mixing_naive_and_aware(self):
        """One legacy naive timestamp + one newer aware timestamp.
        String sort would pick the aware one as oldest (because '+' < ':').
        Datetime comparison must pick the actually-older naive one."""
        items = [
            # 实际更早,但格式 naive(legacy 写入)
            _make_store_item("k-old", {
                "content": "old", "type": "fact",
                "lifecycle": "active",
                "confidence": 0.9,
                "metadata": {},
                "created_at": "2025-01-01T00:00:00",  # naive
            }),
            # 实际更晚,但格式 aware
            _make_store_item("k-new", {
                "content": "new", "type": "fact",
                "lifecycle": "active",
                "confidence": 0.9,
                "metadata": {},
                "created_at": "2026-06-15T00:00:00+00:00",  # aware
            }),
        ]
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store
            data = await ms_mod.memory_service.stats(
                principal=Principal.user("u-1")
            )
        # naive 字符串实际更早(2025-01-01) → oldest
        assert data["oldest"] == "2025-01-01T00:00:00"
        assert data["newest"] == "2026-06-15T00:00:00+00:00"

    @pytest.mark.asyncio
    async def test_oldest_newest_corrupt_timestamp_skipped(self):
        """损坏的 created_at(非 ISO)应被跳过,不影响其他记录的统计。"""
        items = [
            _make_store_item("k-good", {
                "content": "g", "type": "fact",
                "lifecycle": "active", "confidence": 0.9,
                "metadata": {},
                "created_at": "2026-06-15T00:00:00+00:00",
            }),
            _make_store_item("k-bad", {
                "content": "b", "type": "fact",
                "lifecycle": "active", "confidence": 0.9,
                "metadata": {},
                "created_at": "garbage",
            }),
        ]
        pool_mock, _ = _mock_pool_with_conn()
        with patch("sage.modules.memory.memory_service.get_store") as gs, \
             patch("sage.modules.memory.memory_service.pool", pool_mock):
            store = AsyncMock()
            store.asearch = AsyncMock(return_value=items)
            gs.return_value = store
            data = await ms_mod.memory_service.stats(
                principal=Principal.user("u-1")
            )
        # 两条都计入 active_total
        assert data["active_total"] == 2
        # 仅好的进 oldest/newest
        assert data["oldest"] == "2026-06-15T00:00:00+00:00"
        assert data["newest"] == "2026-06-15T00:00:00+00:00"


# =============================================================================
# rc.2 _to_record 字段对等 — Phase 5
# =============================================================================


class TestToRecordLifecycleFields:
    """_to_record 必须把所有生命周期字段从 value 映射到 MemoryRecord 上,
    否则前端徽章/详情抽屉/revive 弹窗会缺字段。"""

    def test_full_lifecycle_fields_round_trip(self):
        item = _make_store_item("k-1", {
            "content": "x", "type": "goal",
            "keyword": "kw", "confidence": 0.9,
            "source_session": "sess-1",
            "entities": ["e1"],
            "metadata": {"source": "chat", "extra": "val"},
            "created_at": "2026-06-15T10:00:00+00:00",
            "updated_at": "2026-06-16T10:00:00+00:00",
            "lifecycle": "forgotten",
            "forget_policy": {
                "kind": "goal", "goal_description": "do x",
                "completed": True,
                "completed_at": "2026-06-16T10:00:00+00:00",
                "max_age_days": 30,
            },
            "forgotten_at": "2026-06-16T10:00:00+00:00",
            "forgotten_reason": "goal_completed",
            "superseded_by": None,
            "is_pinned": False,
            "revived_at": None,
        })
        record = ms_mod.MemoryService._to_record(item)
        # Core fields
        assert record.key == "k-1"
        assert record.content == "x"
        assert record.type == "goal"
        assert record.keyword == "kw"
        assert record.confidence == 0.9
        assert record.source_session == "sess-1"
        assert record.source == "chat"
        assert record.entities == ["e1"]
        assert record.metadata == {"source": "chat", "extra": "val"}
        # Lifecycle fields
        assert record.lifecycle == "forgotten"
        assert record.forget_policy == {
            "kind": "goal", "goal_description": "do x",
            "completed": True,
            "completed_at": "2026-06-16T10:00:00+00:00",
            "max_age_days": 30,
        }
        assert record.forgotten_at == "2026-06-16T10:00:00"  # truncated to 19 chars
        assert record.forgotten_reason == "goal_completed"
        assert record.superseded_by is None
        assert record.is_pinned is False
        assert record.revived_at is None

    def test_old_data_without_lifecycle_defaults_to_active(self):
        """老数据没有 lifecycle / forget_policy / is_pinned 等字段,
        _to_record 应该填默认值,行为与升级前一致。"""
        item = _make_store_item("k-1", {
            "content": "old", "type": "fact",
            "confidence": 0.8,
            "created_at": "2026-01-01T00:00:00",  # naive,老格式
        })
        record = ms_mod.MemoryService._to_record(item)
        assert record.lifecycle == "active"
        assert record.forget_policy is None
        assert record.forgotten_at is None
        assert record.forgotten_reason is None
        assert record.is_pinned is False
        assert record.revived_at is None

    def test_pinned_active_record(self):
        item = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active", "is_pinned": True,
            "created_at": "2026-06-15T10:00:00+00:00",
        })
        record = ms_mod.MemoryService._to_record(item)
        assert record.lifecycle == "active"
        assert record.is_pinned is True

    def test_revived_record_has_revived_at(self):
        item = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active",
            "revived_at": "2026-06-17T10:00:00+00:00",
            "created_at": "2026-06-15T10:00:00+00:00",
        })
        record = ms_mod.MemoryService._to_record(item)
        assert record.revived_at == "2026-06-17T10:00:00"

    def test_ttl_policy_passed_through_as_dict(self):
        """forget_policy 在 record 上是 dict,前端按 kind 分支渲染。"""
        item = _make_store_item("k-1", {
            "content": "x", "type": "fact",
            "lifecycle": "active",
            "forget_policy": {"kind": "ttl", "expires_at": "2030-01-01T00:00:00+00:00"},
            "created_at": "2026-06-15T10:00:00+00:00",
        })
        record = ms_mod.MemoryService._to_record(item)
        assert isinstance(record.forget_policy, dict)
        assert record.forget_policy["kind"] == "ttl"
        assert record.forget_policy["expires_at"] == "2030-01-01T00:00:00+00:00"
