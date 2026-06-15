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

Post Layer-1 refactor: the KB SQL moved to ``kb_service`` — tests now
mock the service instead of raw ``pool``.
"""
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException


KB_ID = "00000000-0000-0000-0000-00000000bb01"
USER_ID = "00000000-0000-0000-0000-00000000cc01"


class TestGetKnowledgeBaseTriState:
    @pytest.mark.asyncio
    async def test_unknown_kb_returns_404_not_403(self):
        """KB row is None → 404, never consults membership."""
        from sage.modules.knowledge.knowledge_bases_api import get_knowledge_base

        with patch("sage.modules.knowledge.knowledge_bases_api.kb_service") as svc:
            svc.get_by_id = AsyncMock(return_value=None)
            svc.get_member_role = AsyncMock()
            with pytest.raises(HTTPException) as exc:
                await get_knowledge_base(KB_ID, current_user={"id": USER_ID})
        assert exc.value.status_code == 404
        svc.get_member_role.assert_not_called()

    @pytest.mark.asyncio
    async def test_existing_kb_no_membership_returns_403(self):
        """Row exists, no membership → 403 (distinct from 404)."""
        from sage.modules.knowledge.knowledge_bases_api import get_knowledge_base

        kb = {"id": KB_ID, "workspace_id": "ws-id", "name": "Alpha",
              "description": "desc", "status": "active",
              "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-06-01T00:00:00Z"}

        with patch("sage.modules.knowledge.knowledge_bases_api.kb_service") as svc:
            svc.get_by_id = AsyncMock(return_value=kb)
            svc.get_member_role = AsyncMock(return_value=None)
            with pytest.raises(HTTPException) as exc:
                await get_knowledge_base(KB_ID, current_user={"id": USER_ID})
        assert exc.value.status_code == 403

    @pytest.mark.asyncio
    async def test_existing_kb_with_membership_returns_200(self):
        """Row exists, user has 'owner' role → response with aggregations."""
        from sage.modules.knowledge.knowledge_bases_api import get_knowledge_base

        kb = {"id": KB_ID, "workspace_id": "ws-id", "name": "Alpha",
              "description": "desc", "status": "active",
              "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-06-01T00:00:00Z"}

        with patch("sage.modules.knowledge.knowledge_bases_api.kb_service") as svc:
            svc.get_by_id = AsyncMock(return_value=kb)
            svc.get_member_role = AsyncMock(return_value="owner")
            svc.aggregate_stats = AsyncMock(return_value={
                KB_ID: {
                    "document_count": 0, "ready_document_count": 0,
                    "processing_document_count": 0, "failed_document_count": 0,
                    "total_size_bytes": 0, "chunk_count": 0, "agent_count": 0,
                }
            })
            resp = await get_knowledge_base(KB_ID, current_user={"id": USER_ID})
        assert resp.id == KB_ID
        assert resp.role == "owner"
        assert resp.name == "Alpha"
        assert resp.document_count == 0
        assert resp.chunk_count == 0
        assert resp.agent_count == 0
