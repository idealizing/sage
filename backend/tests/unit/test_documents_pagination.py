"""Unit tests for the paginated document list + status-summary + batch
endpoints (Phase 0).

We invoke the endpoint functions directly (not via TestClient) so the
HTTPBearer auth dependency is bypassed. We mock pool + permission_service
to control the DB and access-check paths.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from sage.modules.knowledge.documents_api import (
    list_documents,
    get_documents_status_summary,
    batch_delete_documents,
    batch_reindex_documents,
)

KB_ID = "00000000-0000-0000-0000-00000000bb01"
USER_ID = "00000000-0000-0000-0000-00000000cc01"
DOC_1 = "00000000-0000-0000-0000-00000000dd01"
DOC_2 = "00000000-0000-0000-0000-00000000dd02"
DOC_3 = "00000000-0000-0000-0000-00000000dd03"


def _conn_with_results(results):
    """Return a mock conn whose ``execute`` returns successive results from the iterable."""
    conn = AsyncMock()
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=conn)
    cm.__aexit__ = AsyncMock(return_value=None)

    iter_results = iter(results)

    def _result():
        try:
            item = next(iter_results)
        except StopIteration:
            item = []
        m = MagicMock()
        m.fetchall = AsyncMock(return_value=item if isinstance(item, list) else [])
        m.fetchone = AsyncMock(return_value=item if not isinstance(item, list) else None)
        return m

    conn.execute = AsyncMock(side_effect=lambda *a, **kw: _result())
    pool = MagicMock()
    pool.connection = MagicMock(return_value=cm)
    return pool, conn


class TestListDocumentsPagination:
    @pytest.mark.asyncio
    async def test_returns_envelope_shape(self):
        # SELECT list: 12 columns matching the actual SQL.
        rows = [
            (DOC_1, KB_ID, "alpha.pdf", "pdf", "application/pdf", 1024, "ready",
             "2026-06-01 00:00:00", DOC_1 + "-r1", None, None, None),
            (DOC_2, KB_ID, "beta.md", "md", "text/markdown", 2048, "parsing",
             "2026-06-02 00:00:00", DOC_2 + "-r1", None, "running", 30),
        ]
        mock_pool, _ = _conn_with_results([(2,), rows])

        with patch("sage.modules.knowledge.documents_api.permission_service") as perms, \
             patch("sage.modules.knowledge.documents_api.pool", mock_pool):
            perms.can_access_knowledge_base = AsyncMock(return_value=True)
            r = await list_documents(
                KB_ID, page=1, page_size=10, q=None, status_filter=None,
                current_user={"id": USER_ID},
            )

        assert r.total == 2
        assert r.page == 1
        assert r.page_size == 10
        assert len(r.items) == 2
        assert r.items[0].filename == "alpha.pdf"
        assert r.items[0].status == "ready"
        assert r.items[1].status == "parsing"
        assert r.items[1].job_progress == 30

    @pytest.mark.asyncio
    async def test_filename_search_uses_ilike(self):
        captured_sql = []
        captured_params = []
        mock_pool, conn = _conn_with_results([(0,), []])

        async def execute(sql, params=None):
            captured_sql.append(sql)
            captured_params.append(params)
            m = MagicMock()
            m.fetchall = AsyncMock(return_value=[])
            m.fetchone = AsyncMock(return_value=(0,))
            return m
        conn.execute = AsyncMock(side_effect=execute)

        with patch("sage.modules.knowledge.documents_api.permission_service") as perms, \
             patch("sage.modules.knowledge.documents_api.pool", mock_pool):
            perms.can_access_knowledge_base = AsyncMock(return_value=True)
            await list_documents(
                KB_ID, page=1, page_size=20, q="alpha", status_filter=None,
                current_user={"id": USER_ID},
            )

        assert any("ILIKE" in s for s in captured_sql)
        # Params carry the LIKE pattern; assert that "alpha" appears as a
        # substring of any element across all captured params lists.
        all_param_values = [v for p in captured_params for v in (p or [])]
        assert any(isinstance(v, str) and "alpha" in v for v in all_param_values)

    @pytest.mark.asyncio
    async def test_status_filter_in_where(self):
        captured_sql = []
        mock_pool, conn = _conn_with_results([(0,), []])

        async def execute(sql, params=None):
            captured_sql.append(sql)
            m = MagicMock()
            m.fetchall = AsyncMock(return_value=[])
            m.fetchone = AsyncMock(return_value=(0,))
            return m
        conn.execute = AsyncMock(side_effect=execute)

        with patch("sage.modules.knowledge.documents_api.permission_service") as perms, \
             patch("sage.modules.knowledge.documents_api.pool", mock_pool):
            perms.can_access_knowledge_base = AsyncMock(return_value=True)
            await list_documents(
                KB_ID, page=1, page_size=20, q=None, status_filter="failed",
                current_user={"id": USER_ID},
            )

        assert any("d.status = %s" in s for s in captured_sql)

    @pytest.mark.asyncio
    async def test_forbidden_returns_403(self):
        from fastapi import HTTPException
        with patch("sage.modules.knowledge.documents_api.permission_service") as perms:
            perms.can_access_knowledge_base = AsyncMock(return_value=False)
            with pytest.raises(HTTPException) as exc:
                await list_documents(
                    KB_ID, page=1, page_size=20, q=None, status_filter=None,
                    current_user={"id": USER_ID},
                )
        assert exc.value.status_code == 403


class TestStatusSummary:
    @pytest.mark.asyncio
    async def test_filters_to_requested_ids(self):
        rows = [
            (DOC_1, "ready", DOC_1 + "-r1", None, None, None),
            (DOC_2, "parsing", DOC_2 + "-r1", None, "running", 30),
        ]
        mock_pool, _ = _conn_with_results([rows])
        with patch("sage.modules.knowledge.documents_api.permission_service") as perms, \
             patch("sage.modules.knowledge.documents_api.pool", mock_pool):
            perms.can_access_knowledge_base = AsyncMock(return_value=True)
            r = await get_documents_status_summary(
                KB_ID, ids=f"{DOC_1},{DOC_2}",
                current_user={"id": USER_ID},
            )
        assert len(r) == 2
        assert r[0].id == DOC_1
        assert r[0].status == "ready"
        assert r[1].status == "parsing"
        assert r[1].job_progress == 30

    @pytest.mark.asyncio
    async def test_no_ids_uses_pending_status_filter(self):
        captured_sql = []
        mock_pool, conn = _conn_with_results([[]])

        async def execute(sql, params=None):
            captured_sql.append(sql)
            m = MagicMock()
            m.fetchall = AsyncMock(return_value=[])
            return m
        conn.execute = AsyncMock(side_effect=execute)

        with patch("sage.modules.knowledge.documents_api.permission_service") as perms, \
             patch("sage.modules.knowledge.documents_api.pool", mock_pool):
            perms.can_access_knowledge_base = AsyncMock(return_value=True)
            await get_documents_status_summary(
                KB_ID, ids=None,
                current_user={"id": USER_ID},
            )
        assert any("status NOT IN" in s for s in captured_sql)


class TestBatchDelete:
    @pytest.mark.asyncio
    async def test_skips_forbidden_and_not_found(self):
        # DOC_1 and DOC_3 exist; DOC_2 does not.
        doc_rows = [(DOC_1, KB_ID), (DOC_3, KB_ID)]
        # Per-doc UPDATE + INSERT: 4 calls (2 docs × 2 ops each).
        mock_pool, _ = _conn_with_results([doc_rows, [], [], []])
        with patch("sage.modules.knowledge.documents_api.permission_service") as perms, \
             patch("sage.modules.knowledge.documents_api.pool", mock_pool), \
             patch("sage.modules.knowledge.documents_api.audit_log_service") as audit:
            audit.log_event = AsyncMock(return_value="audit-id")
            perms.get_user_knowledge_base_role = AsyncMock(return_value="editor")
            r = await batch_delete_documents(
                request=MagicMock(document_ids=[DOC_1, DOC_2, DOC_3]),
                current_user={"id": USER_ID},
            )
        assert sorted(r["deleted"]) == sorted([DOC_1, DOC_3])
        assert r["deleted_count"] == 2
        assert len(r["skipped"]) == 1
        assert r["skipped"][0]["id"] == DOC_2
        assert r["skipped"][0]["reason"] == "not_found"
        # One summary audit row per batch (not one per item).
        assert audit.log_event.await_count == 1
        kwargs = audit.log_event.await_args.kwargs
        assert kwargs["action"] == "document.batch_delete"
        assert kwargs["details"]["deleted_count"] == 2
        assert kwargs["details"]["skipped_count"] == 1

    @pytest.mark.asyncio
    async def test_skips_forbidden(self):
        # The SELECT doc rows still happens before the per-doc role check.
        doc_rows = [(DOC_1, KB_ID)]
        mock_pool, _ = _conn_with_results([doc_rows, [], []])
        with patch("sage.modules.knowledge.documents_api.permission_service") as perms, \
             patch("sage.modules.knowledge.documents_api.pool", mock_pool), \
             patch("sage.modules.knowledge.documents_api.audit_log_service") as audit:
            audit.log_event = AsyncMock(return_value="audit-id")
            perms.get_user_knowledge_base_role = AsyncMock(return_value="viewer")
            r = await batch_delete_documents(
                request=MagicMock(document_ids=[DOC_1]),
                current_user={"id": USER_ID},
            )
        assert r["deleted"] == []
        assert r["skipped"][0]["reason"] == "forbidden"


class TestBatchReindex:
    @pytest.mark.asyncio
    async def test_creates_revision_per_doc(self):
        doc_rows = [(DOC_1, KB_ID), (DOC_2, KB_ID)]
        # SELECT docs, then 3 statements per doc (revision insert, doc update, job insert).
        mock_pool, _ = _conn_with_results([doc_rows, [], [], [], [], [], []])
        with patch("sage.modules.knowledge.documents_api.permission_service") as perms, \
             patch("sage.modules.knowledge.documents_api.pool", mock_pool), \
             patch("sage.modules.knowledge.documents_api.audit_log_service") as audit:
            audit.log_event = AsyncMock(return_value="audit-id")
            perms.get_user_knowledge_base_role = AsyncMock(return_value="owner")
            r = await batch_reindex_documents(
                request=MagicMock(document_ids=[DOC_1, DOC_2]),
                current_user={"id": USER_ID},
            )
        assert sorted(x["id"] for x in r["reindexed"]) == sorted([DOC_1, DOC_2])
        assert r["reindexed_count"] == 2
        assert r["skipped"] == []
        assert audit.log_event.await_count == 1
        assert audit.log_event.await_args.kwargs["action"] == "document.batch_reindex"

    @pytest.mark.asyncio
    async def test_skips_forbidden(self):
        doc_rows = [(DOC_1, KB_ID)]
        mock_pool, _ = _conn_with_results([doc_rows, [], []])
        with patch("sage.modules.knowledge.documents_api.permission_service") as perms, \
             patch("sage.modules.knowledge.documents_api.pool", mock_pool), \
             patch("sage.modules.knowledge.documents_api.audit_log_service") as audit:
            audit.log_event = AsyncMock(return_value="audit-id")
            perms.get_user_knowledge_base_role = AsyncMock(return_value="viewer")
            r = await batch_reindex_documents(
                request=MagicMock(document_ids=[DOC_1]),
                current_user={"id": USER_ID},
            )
        assert r["reindexed"] == []
        assert r["skipped"][0]["reason"] == "forbidden"
