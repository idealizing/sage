"""Unit tests for the agent KB-scope validator (P1 #9)."""
import pytest
from unittest.mock import AsyncMock, MagicMock

from fastapi import HTTPException


def _make_conn(rows=None):
    """Build a mock connection whose execute() returns ``rows`` via fetchall."""
    mock_conn = AsyncMock()
    cursor = MagicMock()
    cursor.fetchall = AsyncMock(return_value=rows or [])
    mock_conn.execute = AsyncMock(return_value=cursor)
    return mock_conn


class TestValidateKbScope:
    @pytest.mark.asyncio
    async def test_empty_kb_ids_is_noop(self):
        from sage.modules.mcp_server.api import _validate_kb_scope
        conn = AsyncMock()
        # No SQL should be issued.
        await _validate_kb_scope(conn, "ws-1", [])
        assert conn.execute.await_count == 0

    @pytest.mark.asyncio
    async def test_all_kb_ids_exist_passes(self):
        from sage.modules.mcp_server.api import _validate_kb_scope
        conn = _make_conn([("kb-1",), ("kb-2",)])
        # Should not raise
        await _validate_kb_scope(conn, "ws-1", ["kb-1", "kb-2"])

    @pytest.mark.asyncio
    async def test_missing_kb_id_raises_400(self):
        from sage.modules.mcp_server.api import _validate_kb_scope
        # Only kb-1 returned; kb-2 is missing
        conn = _make_conn([("kb-1",)])
        with pytest.raises(HTTPException) as exc:
            await _validate_kb_scope(conn, "ws-1", ["kb-1", "kb-2"])
        assert exc.value.status_code == 400
        assert "kb-2" in exc.value.detail

    @pytest.mark.asyncio
    async def test_cross_workspace_kb_id_rejected(self):
        """A KB that exists but belongs to a different workspace is filtered
        out by the SQL (workspace_id = %s), so the validator rejects it."""
        from sage.modules.mcp_server.api import _validate_kb_scope
        # SQL returns empty because the workspace_id filter excludes it
        conn = _make_conn([])
        with pytest.raises(HTTPException) as exc:
            await _validate_kb_scope(conn, "ws-1", ["foreign-kb"])
        assert exc.value.status_code == 400
        assert "foreign-kb" in exc.value.detail

    @pytest.mark.asyncio
    async def test_archived_kb_id_rejected(self):
        """KB with status='archived' is excluded by the SQL WHERE clause."""
        from sage.modules.mcp_server.api import _validate_kb_scope
        conn = _make_conn([])
        with pytest.raises(HTTPException) as exc:
            await _validate_kb_scope(conn, "ws-1", ["archived-kb"])
        assert exc.value.status_code == 400

    @pytest.mark.asyncio
    async def test_sql_uses_workspace_status_active_filter(self):
        """The validator SQL filters by workspace_id AND status='active' AND id=ANY()."""
        from sage.modules.mcp_server.api import _validate_kb_scope
        conn = _make_conn([("kb-1",)])
        await _validate_kb_scope(conn, "ws-1", ["kb-1"])
        sql = conn.execute.await_args[0][0]
        assert "workspace_id = %s" in sql
        assert "status = 'active'" in sql
        assert "id = ANY(%s::uuid[])" in sql
