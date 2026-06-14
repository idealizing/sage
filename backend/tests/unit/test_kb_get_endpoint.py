"""Unit tests for GET /api/v1/knowledge-bases/{id} (Phase 1.1 hotfix).

The frontend depends on this endpoint correctly distinguishing:

  - 200: KB exists AND the user is a member
  - 404: KB does not exist (no such row)
  - 403: KB exists, but the user has no membership

Before the fix, the order was: ``can_access`` → 403 if False. Because
``can_access`` joins ``kb_members`` and that join returns 0 rows for a
nonexistent KB, the user got 403 instead of 404 — the frontend blanked
out on direct deep-links to unknown KBs.

The fix reorders: fetch the row first, return 404 if missing, then check
membership and return 403 if the user has none.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException


KB_ID = "00000000-0000-0000-0000-00000000bb01"
USER_ID = "00000000-0000-0000-0000-00000000cc01"


def _wire_pool_with(*, kb_row):
    """Return (mock_pool, mock_conn) where the KB SELECT yields ``kb_row``.

    The aggregation query (after a successful row fetch) returns empty
    rows; the test cases that need aggregation to be reachable assert on
    the call counts, not on aggregation values.
    """
    conn = AsyncMock()
    results = iter([kb_row, []])
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=conn)
    cm.__aexit__ = AsyncMock(return_value=None)

    async def execute(*args, **kwargs):
        try:
            row = next(results)
        except StopIteration:
            row = []
        m = MagicMock()
        m.fetchone = AsyncMock(return_value=row if not isinstance(row, list) else None)
        m.fetchall = AsyncMock(return_value=row if isinstance(row, list) else [])
        return m

    conn.execute = AsyncMock(side_effect=execute)
    pool = MagicMock()
    pool.connection = MagicMock(return_value=cm)
    return pool, conn


class TestGetKnowledgeBaseTriState:
    @pytest.mark.asyncio
    async def test_unknown_kb_returns_404_not_403(self):
        """Hotfix: row fetch first, 404 if missing — never 403 for unknown ids."""
        from sage.modules.knowledge.knowledge_bases_api import get_knowledge_base

        mock_pool, _ = _wire_pool_with(kb_row=None)

        with patch("sage.modules.knowledge.knowledge_bases_api.pool", mock_pool), \
             patch("sage.modules.knowledge.knowledge_bases_api.permission_service") as perms:
            # The membership check MUST NOT be the first gate. If it were,
            # this assertion would be 403 instead of 404.
            perms.get_user_knowledge_base_role = AsyncMock(return_value=None)
            with pytest.raises(HTTPException) as exc:
                await get_knowledge_base(KB_ID, current_user={"id": USER_ID})
        assert exc.value.status_code == 404
        # Sanity: we never even consulted the membership check (the row
        # fetch was the first thing the handler did).
        perms.get_user_knowledge_base_role.assert_not_called()

    @pytest.mark.asyncio
    async def test_existing_kb_no_membership_returns_403(self):
        """Row exists, no membership → 403 (distinct from 404)."""
        from sage.modules.knowledge.knowledge_bases_api import get_knowledge_base

        kb_row = (KB_ID, "ws-id", "Alpha", "desc", "active",
                  "2026-01-01T00:00:00Z", "2026-06-01T00:00:00Z")
        mock_pool, _ = _wire_pool_with(kb_row=kb_row)

        with patch("sage.modules.knowledge.knowledge_bases_api.pool", mock_pool), \
             patch("sage.modules.knowledge.knowledge_bases_api.permission_service") as perms:
            perms.get_user_knowledge_base_role = AsyncMock(return_value=None)
            with pytest.raises(HTTPException) as exc:
                await get_knowledge_base(KB_ID, current_user={"id": USER_ID})
        assert exc.value.status_code == 403

    @pytest.mark.asyncio
    async def test_existing_kb_with_membership_returns_200(self):
        """Row exists, user has 'owner' role → response with aggregations."""
        from sage.modules.knowledge.knowledge_bases_api import get_knowledge_base

        kb_row = (KB_ID, "ws-id", "Alpha", "desc", "active",
                  "2026-01-01T00:00:00Z", "2026-06-01T00:00:00Z")
        mock_pool, _ = _wire_pool_with(kb_row=kb_row)

        with patch("sage.modules.knowledge.knowledge_bases_api.pool", mock_pool), \
             patch("sage.modules.knowledge.knowledge_bases_api.permission_service") as perms:
            perms.get_user_knowledge_base_role = AsyncMock(return_value="owner")
            resp = await get_knowledge_base(KB_ID, current_user={"id": USER_ID})
        assert resp.id == KB_ID
        assert resp.role == "owner"
        assert resp.name == "Alpha"
        # Aggregation fields come from _aggregate_kb_stats — empty rows here
        # so they all default to 0 (the EmptyStats fallback).
        assert resp.document_count == 0
        assert resp.chunk_count == 0
        assert resp.agent_count == 0
