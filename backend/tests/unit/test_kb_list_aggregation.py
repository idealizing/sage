"""Unit tests for the KB list aggregation (Phase 0).

Verifies that:
  - ``list_knowledge_bases`` populates the per-KB aggregation fields
    (document_count, ready/pending/failed counts, chunk_count,
    total_size_bytes, agent_count, updated_at) correctly.
  - The aggregation merges by kb_id; KBs with no docs/chunks/agents
    get zero defaults.
  - Agent count counts NULL-allowed_kb_ids agents (all-access) plus
    explicit-subset members.
"""
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

KB_WS = "00000000-0000-0000-0000-00000000aa01"
KB_ID_1 = "00000000-0000-0000-0000-00000000bb01"
KB_ID_2 = "00000000-0000-0000-0000-00000000bb02"
USER_ID = "00000000-0000-0000-0000-00000000cc01"


def _kb_rows():
    """Two KBs in the user's accessible list."""
    return [
        {
            "id": KB_ID_1,
            "name": "Alpha",
            "description": "first",
            "status": "active",
            "updated_at": datetime(2026, 6, 1),
            "role": "owner",
            "created_at": datetime(2026, 5, 1),
        },
        {
            "id": KB_ID_2,
            "name": "Beta",
            "description": None,
            "status": "active",
            "updated_at": datetime(2026, 6, 10),
            "role": "editor",
            "created_at": datetime(2026, 4, 1),
        },
    ]


def _wire_pool(mock_pool, *, doc_rows, chunk_rows, agent_rows):
    """Build a mock pool whose connection() yields a single conn whose
    ``execute`` returns the right fetchall depending on the SQL it sees.

    We don't try to differentiate queries — we just give them the doc/chunk/
    agent rows in order. The aggregation logic merges by kb_id, so a single
    ``fetchall`` returning doc rows is enough as long as we know which
    responses come back for which call.
    """
    conn = AsyncMock()
    results = iter([doc_rows, chunk_rows, agent_rows])
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=conn)
    cm.__aexit__ = AsyncMock(return_value=None)
    mock_pool.connection = MagicMock(return_value=cm)

    async def execute(*args, **kwargs):
        # Pick the next result in order. The handler is permissive.
        try:
            return MagicMock(fetchall=AsyncMock(return_value=next(results)),
                             fetchone=AsyncMock(return_value=None))
        except StopIteration:
            return MagicMock(fetchall=AsyncMock(return_value=[]),
                             fetchone=AsyncMock(return_value=None))
    conn.execute = AsyncMock(side_effect=execute)
    return conn


class TestListKnowledgeBasesAggregation:
    @pytest.mark.asyncio
    async def test_aggregates_per_kb(self):
        from sage.modules.knowledge.services.knowledge_service import knowledge_service
        from sage.modules.knowledge.services import permission_service as perm_mod
        from sage.modules.knowledge.services.principal import Principal

        with patch.object(perm_mod.PermissionService, "get_user_allowed_knowledge_bases",
                          new=AsyncMock(return_value=_kb_rows())), \
             patch("sage.modules.knowledge.services.knowledge_service.pool") as mock_pool:
            # doc_rows:  KB1 has 3 docs (1 ready, 1 processing, 1 failed, 12kb);
            #            KB2 has 0 docs.
            doc_rows = [(KB_ID_1, 3, 1, 1, 1, 12000)]
            # chunk_rows: KB1 has 7 chunks, KB2 has 0.
            chunk_rows = [(KB_ID_1, 7)]
            # agent_rows: KB1 has 2 agents (one all-access, one explicit), KB2 has 0.
            agent_rows = [(KB_ID_1, 2)]
            _wire_pool(mock_pool, doc_rows=doc_rows, chunk_rows=chunk_rows, agent_rows=agent_rows)

            kbs = await knowledge_service.list_knowledge_bases(
                KB_WS, principal=Principal.user(USER_ID)
            )

        assert len(kbs) == 2
        kb1 = next(k for k in kbs if k.id == KB_ID_1)
        kb2 = next(k for k in kbs if k.id == KB_ID_2)

        assert kb1.document_count == 3
        assert kb1.ready_document_count == 1
        assert kb1.processing_document_count == 1
        assert kb1.failed_document_count == 1
        assert kb1.total_size_bytes == 12000
        assert kb1.chunk_count == 7
        assert kb1.agent_count == 2
        assert kb1.updated_at == datetime(2026, 6, 1)

        # KB2: no rows from any aggregation; defaults are zero.
        assert kb2.document_count == 0
        assert kb2.ready_document_count == 0
        assert kb2.processing_document_count == 0
        assert kb2.failed_document_count == 0
        assert kb2.total_size_bytes == 0
        assert kb2.chunk_count == 0
        assert kb2.agent_count == 0

    @pytest.mark.asyncio
    async def test_empty_list_returns_empty(self):
        from sage.modules.knowledge.services.knowledge_service import knowledge_service
        from sage.modules.knowledge.services import permission_service as perm_mod
        from sage.modules.knowledge.services.principal import Principal

        with patch.object(perm_mod.PermissionService, "get_user_allowed_knowledge_bases",
                          new=AsyncMock(return_value=[])):
            kbs = await knowledge_service.list_knowledge_bases(
                KB_WS, principal=Principal.user(USER_ID)
            )
        assert kbs == []


class TestPermissionServiceIncludeArchived:
    @pytest.mark.asyncio
    async def test_default_excludes_archived(self):
        from sage.modules.knowledge.services.permission_service import PermissionService

        captured_sql = []
        captured_params = []

        async def fake_execute(sql, params=None):
            captured_sql.append(sql)
            captured_params.append(params)
            m = MagicMock()
            m.fetchall = AsyncMock(return_value=[])
            return m

        conn = AsyncMock()
        conn.execute = AsyncMock(side_effect=fake_execute)
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=conn)
        cm.__aexit__ = AsyncMock(return_value=None)

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_pool.connection = MagicMock(return_value=cm)
            service = PermissionService()
            await service.get_user_allowed_knowledge_bases(USER_ID, KB_WS)

        assert len(captured_sql) == 1
        assert "kb.status = 'active'" in captured_sql[0]
        assert "kb.status IN ('active', 'archived')" not in captured_sql[0]

    @pytest.mark.asyncio
    async def test_include_archived_true(self):
        from sage.modules.knowledge.services.permission_service import PermissionService

        captured_sql = []

        async def fake_execute(sql, params=None):
            captured_sql.append(sql)
            m = MagicMock()
            m.fetchall = AsyncMock(return_value=[])
            return m

        conn = AsyncMock()
        conn.execute = AsyncMock(side_effect=fake_execute)
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=conn)
        cm.__aexit__ = AsyncMock(return_value=None)

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_pool.connection = MagicMock(return_value=cm)
            service = PermissionService()
            await service.get_user_allowed_knowledge_bases(USER_ID, KB_WS, include_archived=True)

        assert "kb.status IN ('active', 'archived')" in captured_sql[0]


class TestAggregateKBAgentCountArchived:
    """P0.5: archived KBs must report ``agent_count = 0`` even when an agent
    with NULL allowed_kb_ids (all-access) lives in the same workspace.

    The fix lives in ``_aggregate_kb_stats`` (knowledge_bases_api.py:149):
    the LEFT JOIN agents ON clause now includes ``AND kb.status = 'active'``
    so archived KB rows in the output map stay at the zero default.
    """

    @pytest.mark.asyncio
    async def test_archived_kb_agent_count_is_zero(self):
        from sage.modules.knowledge.knowledge_bases_api import _aggregate_kb_stats

        # Two KBs: one active (KB_ID_1), one archived (KB_ID_2).
        # The agent JOIN is what we care about: even if a row joins, the
        # archived-KB ON clause filter should drop it.
        agent_rows = [
            (KB_ID_1, 2),  # active KB sees 2 agents
            # Note: no row for KB_ID_2 in agent_rows — the SQL filter
            # prevents the LEFT JOIN from picking it up because
            # ``kb.status = 'active'`` fails for archived KBs.
        ]
        mock_pool, _ = _wire_pool_aggregate(
            doc_rows=[],
            chunk_rows=[],
            agent_rows=agent_rows,
        )

        with patch("sage.modules.knowledge.knowledge_bases_api.pool", mock_pool):
            stats = await _aggregate_kb_stats([KB_ID_1, KB_ID_2])

        # Active KB: 2 agents reported.
        assert stats[KB_ID_1]["agent_count"] == 2
        # Archived KB: zero default preserved — the JOIN filter prevented
        # the all-access agent from being counted.
        assert stats[KB_ID_2]["agent_count"] == 0

    @pytest.mark.asyncio
    async def test_aggregate_uses_kb_status_active_in_join(self):
        """Belt-and-suspenders: the JOIN ON clause literally contains the
        archived filter, so a future SQL rewrite can't silently regress."""
        from sage.modules.knowledge.knowledge_bases_api import _aggregate_kb_stats

        captured_sql = []

        async def fake_execute(sql, params=None):
            captured_sql.append(sql)
            m = MagicMock()
            m.fetchall = AsyncMock(return_value=[])
            return m

        conn = AsyncMock()
        conn.execute = AsyncMock(side_effect=fake_execute)
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=conn)
        cm.__aexit__ = AsyncMock(return_value=None)
        mock_pool = MagicMock()
        mock_pool.connection = MagicMock(return_value=cm)

        with patch("sage.modules.knowledge.knowledge_bases_api.pool", mock_pool):
            await _aggregate_kb_stats([KB_ID_1])

        # Find the agents query (3rd of three queries in the helper).
        agent_sql = next(s for s in captured_sql if "LEFT JOIN agents" in s)
        assert "AND kb.status = 'active'" in agent_sql, (
            "P0.5: archived KBs leak into agent_count when the JOIN filter "
            "is missing — see knowledge_bases_api.py:_aggregate_kb_stats"
        )


def _wire_pool_aggregate(*, doc_rows, chunk_rows, agent_rows):
    """Mock pool for the 3-query _aggregate_kb_stats flow.

    Returns (mock_pool, conn). The conn's execute yields results in the
    order: docs, chunks, agents — matching the helper's call order.
    """
    conn = AsyncMock()
    results = iter([doc_rows, chunk_rows, agent_rows])
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=conn)
    cm.__aexit__ = AsyncMock(return_value=None)
    mock_pool = MagicMock()
    mock_pool.connection = MagicMock(return_value=cm)

    async def execute(*args, **kwargs):
        try:
            return MagicMock(
                fetchall=AsyncMock(return_value=next(results)),
                fetchone=AsyncMock(return_value=None),
            )
        except StopIteration:
            return MagicMock(
                fetchall=AsyncMock(return_value=[]),
                fetchone=AsyncMock(return_value=None),
            )
    conn.execute = AsyncMock(side_effect=execute)
    return mock_pool, conn
