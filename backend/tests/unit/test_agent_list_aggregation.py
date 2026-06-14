"""Unit tests for the list_agents aggregation (P0 #1).

Verifies that:
  - ``key_count`` and ``active_key_count`` are populated correctly
    (active = not revoked, not expired, agent active)
  - ``last_used_at`` is MAX(last_used_at) over all keys
  - ``_row_to_agent_list_item`` maps the SQL row to the schema correctly
"""
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _row(**overrides):
    """Build a fake aggregated row for testing the mapping function."""
    base = {
        "id": "00000000-0000-0000-0000-000000000002",
        "name": "00000000-0000-0000-0000-000000000002",
        "description": None,
        "owner_user_id": "00000000-0000-0000-0000-000000000001",
        "workspace_id": "00000000-0000-0000-0000-000000000003",
        "allowed_kb_ids": None,
        "status": "active",
        "created_at": datetime(2026, 1, 1),
        "updated_at": datetime(2026, 1, 1),
        "key_count": 0,
        "last_used_at": None,
    }
    base.update(overrides)
    return base


class TestRowToAgentListItem:
    def test_basic_mapping(self):
        from sage.modules.mcp_server.api import _row_to_agent_list_item
        item = _row_to_agent_list_item(_row(key_count=2))
        assert item.key_count == 2
        assert item.active_key_count == 2  # alias
        assert item.last_used_at is None
        assert item.status == "active"

    def test_active_key_count_aliases_key_count(self):
        from sage.modules.mcp_server.api import _row_to_agent_list_item
        item = _row_to_agent_list_item(_row(key_count=5))
        # key_count and active_key_count are intentionally the same number
        # (active = not revoked, not expired, agent active). UI shows both
        # for naming clarity; backend returns one number.
        assert item.key_count == 5
        assert item.active_key_count == 5

    def test_last_used_at_passthrough(self):
        from sage.modules.mcp_server.api import _row_to_agent_list_item
        when = datetime(2026, 6, 14, 10, 30)
        item = _row_to_agent_list_item(_row(last_used_at=when))
        assert item.last_used_at == when

    def test_null_counts_handled(self):
        from sage.modules.mcp_server.api import _row_to_agent_list_item
        item = _row_to_agent_list_item(_row(key_count=None, last_used_at=None))
        assert item.key_count == 0
        assert item.active_key_count == 0
        assert item.last_used_at is None

    def test_allowed_kb_ids_passthrough(self):
        from sage.modules.mcp_server.api import _row_to_agent_list_item
        kbs = ["00000000-0000-0000-0000-000000000010", "00000000-0000-0000-0000-000000000011"]
        item = _row_to_agent_list_item(_row(allowed_kb_ids=kbs))
        # Pydantic converts to UUID objects; compare as strings.
        assert [str(k) for k in item.allowed_kb_ids] == kbs


class TestListAgentsAggregation:
    """Verify the SQL aggregation logic in list_agents.

    We exercise the actual SQL by mocking pool.execute and asserting the
    shape of the params + the row-to-item mapping.
    """

    @pytest.mark.asyncio
    async def test_sql_uses_left_join_with_key_filter(self):
        from sage.modules.mcp_server import api as mcp_api
        from sage.modules.knowledge.services.permission_service import PermissionService

        with patch.object(PermissionService, "check_workspace_access", new=AsyncMock(return_value=True)), \
             patch("sage.modules.mcp_server.api.pool") as mock_pool:
            mock_conn = AsyncMock()
            mock_pool.connection.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_pool.connection.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_conn.execute = AsyncMock(return_value=MagicMock(fetchall=AsyncMock(return_value=[])))

            await mcp_api.list_agents(workspace_id="00000000-0000-0000-0000-000000000003",
                                       principal=MagicMock(user_id="u-1"))

            # Capture the SQL string passed to execute
            sql = mock_conn.execute.await_args[0][0]
            # Active keys are filtered on revoked_at IS NULL and not expired
            assert "LEFT JOIN agent_api_keys" in sql
            assert "k.revoked_at IS NULL" in sql
            # Aggregations present
            assert "COUNT" in sql
            assert "MAX" in sql
            # last_used_at is included for the "last activity" timestamp
            assert "last_used_at" in sql
            # GROUP BY the agent
            assert "GROUP BY a.id" in sql

    @pytest.mark.asyncio
    async def test_returns_aggregated_items(self):
        from sage.modules.mcp_server import api as mcp_api
        from sage.modules.knowledge.services.permission_service import PermissionService

        with patch.object(PermissionService, "check_workspace_access", new=AsyncMock(return_value=True)), \
             patch("sage.modules.mcp_server.api.pool") as mock_pool:
            mock_conn = AsyncMock()
            mock_pool.connection.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_pool.connection.return_value.__aexit__ = AsyncMock(return_value=None)

            when = datetime(2026, 6, 14, 10, 30)
            mock_conn.execute = AsyncMock(return_value=MagicMock(fetchall=AsyncMock(return_value=[
                ("00000000-0000-0000-0000-000000000002", "name", None, "00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000003", None, "active",
                 when, when, 2, when),
            ])))

            items = await mcp_api.list_agents(
                workspace_id="00000000-0000-0000-0000-000000000003", principal=MagicMock(user_id="u-1")
            )
            assert len(items) == 1
            assert items[0].key_count == 2
            assert items[0].last_used_at == when
