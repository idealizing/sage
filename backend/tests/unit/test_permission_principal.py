"""Unit tests for the Principal-aware PermissionService overloads."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from sage.modules.knowledge.services.principal import Principal


def _wire_pool(mock_pool):
    """Install a connection context manager on a (already-patched) mock_pool.

    Returns the mock_conn. Caller then sets ``mock_conn.execute`` to whatever
    the SUT should see.
    """
    mock_conn = AsyncMock()
    mock_pool.connection.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_pool.connection.return_value.__aexit__ = AsyncMock(return_value=None)
    return mock_conn


def _fetchone_result(row):
    cursor = MagicMock()
    cursor.fetchone = AsyncMock(return_value=row)
    return cursor


def _fetchall_result(rows):
    cursor = MagicMock()
    cursor.fetchall = AsyncMock(return_value=rows)
    return cursor


# =============================================================================
# can_access_kb
# =============================================================================

class TestCanAccessKbUser:
    @pytest.mark.asyncio
    async def test_user_delegates_to_legacy(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as _mp, \
             patch.object(mod.permission_service, "can_access_knowledge_base", new=AsyncMock(return_value=True)) as legacy:
            ok = await mod.permission_service.can_access_kb(Principal.user("u-1"), "kb-1")
            assert ok is True
            legacy.assert_awaited_once_with("u-1", "kb-1")


class TestCanAccessKbAgent:
    @pytest.mark.asyncio
    async def test_agent_null_allowed_kb_in_workspace(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(side_effect=[
                _fetchone_result((None, "ws-1", "active", "active")),       # main lookup
                _fetchone_result(("ws-1", "ws-1")),                          # workspace check
            ])
            ok = await mod.permission_service.can_access_kb(Principal.agent("a-1", "u-1"), "kb-1")
            assert ok is True

    @pytest.mark.asyncio
    async def test_agent_null_allowed_kb_cross_workspace_denied(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(side_effect=[
                _fetchone_result((None, "ws-1", "active", "active")),
                _fetchone_result(("ws-1", "ws-2")),  # KB in different workspace
            ])
            ok = await mod.permission_service.can_access_kb(Principal.agent("a-1", "u-1"), "kb-1")
            assert ok is False

    @pytest.mark.asyncio
    async def test_agent_restricted_allowed_kb_inside_list(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(
                (["11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"],
                 "ws-1", "active", "active")
            ))
            ok = await mod.permission_service.can_access_kb(
                Principal.agent("a-1", "u-1"), "11111111-1111-1111-1111-111111111111"
            )
            assert ok is True

    @pytest.mark.asyncio
    async def test_agent_restricted_allowed_kb_outside_list(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(
                (["11111111-1111-1111-1111-111111111111"], "ws-1", "active", "active")
            ))
            ok = await mod.permission_service.can_access_kb(
                Principal.agent("a-1", "u-1"), "99999999-9999-9999-9999-999999999999"
            )
            assert ok is False

    @pytest.mark.asyncio
    async def test_agent_suspended_denied(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(
                (None, "ws-1", "suspended", "active")
            ))
            ok = await mod.permission_service.can_access_kb(Principal.agent("a-1", "u-1"), "kb-1")
            assert ok is False

    @pytest.mark.asyncio
    async def test_agent_kb_archived_denied(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(
                (None, "ws-1", "active", "archived")
            ))
            ok = await mod.permission_service.can_access_kb(Principal.agent("a-1", "u-1"), "kb-1")
            assert ok is False


# =============================================================================
# can_read_document
# =============================================================================

class TestCanReadDocument:
    @pytest.mark.asyncio
    async def test_document_not_found(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(None))
            ok = await mod.permission_service.can_read_document(Principal.user("u-1"), "doc-1")
            assert ok is False

    @pytest.mark.asyncio
    async def test_user_with_kb_access(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool, \
             patch.object(mod.permission_service, "can_access_kb", new=AsyncMock(return_value=True)) as m:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(("kb-1",)))
            ok = await mod.permission_service.can_read_document(Principal.user("u-1"), "doc-1")
            assert ok is True
            m.assert_awaited_once()
            args, _ = m.call_args
            assert args[0] == Principal.user("u-1")
            assert args[1] == "kb-1"

    @pytest.mark.asyncio
    async def test_agent_denied_to_document(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool, \
             patch.object(mod.permission_service, "can_access_kb", new=AsyncMock(return_value=False)):
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(("kb-1",)))
            ok = await mod.permission_service.can_read_document(Principal.agent("a-1", "u-1"), "doc-1")
            assert ok is False


# =============================================================================
# list_accessible_kb_ids
# =============================================================================

class TestListAccessibleKbIdsUser:
    @pytest.mark.asyncio
    async def test_user_delegates_to_legacy(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch.object(mod.permission_service, "get_user_allowed_knowledge_bases", new=AsyncMock(return_value=[
            {"id": "kb-1", "name": "A"}, {"id": "kb-2", "name": "B"},
        ])) as legacy:
            ids = await mod.permission_service.list_accessible_kb_ids(Principal.user("u-1"), "ws-1")
            assert ids == ["kb-1", "kb-2"]
            legacy.assert_awaited_once_with("u-1", "ws-1")


class TestListAccessibleKbIdsAgent:
    @pytest.mark.asyncio
    async def test_agent_not_found_returns_empty(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(None))
            ids = await mod.permission_service.list_accessible_kb_ids(Principal.agent("a-1", "u-1"), "ws-1")
            assert ids == []

    @pytest.mark.asyncio
    async def test_agent_suspended_returns_empty(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(([], "ws-1", "suspended")))
            ids = await mod.permission_service.list_accessible_kb_ids(Principal.agent("a-1", "u-1"), "ws-1")
            assert ids == []

    @pytest.mark.asyncio
    async def test_agent_cross_workspace_returns_empty(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            # Agent is in ws-1, but caller asks for ws-2.
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(([], "ws-1", "active")))
            ids = await mod.permission_service.list_accessible_kb_ids(Principal.agent("a-1", "u-1"), "ws-2")
            assert ids == []

    @pytest.mark.asyncio
    async def test_agent_null_allowed_returns_all_active_in_workspace(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(side_effect=[
                _fetchone_result((None, "ws-1", "active")),
                _fetchall_result([("kb-1",), ("kb-2",)]),
            ])
            ids = await mod.permission_service.list_accessible_kb_ids(Principal.agent("a-1", "u-1"), "ws-1")
            assert ids == ["kb-1", "kb-2"]

    @pytest.mark.asyncio
    async def test_agent_restricted_intersects_with_active_kbs(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch("sage.modules.knowledge.services.permission_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            allowed = ["11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"]
            mock_conn.execute = AsyncMock(side_effect=[
                _fetchone_result((allowed, "ws-1", "active")),
                # KB1 exists, KB2 was deleted -> only KB1 comes back
                _fetchall_result([("11111111-1111-1111-1111-111111111111",)]),
            ])
            ids = await mod.permission_service.list_accessible_kb_ids(Principal.agent("a-1", "u-1"), "ws-1")
            assert ids == ["11111111-1111-1111-1111-111111111111"]


# =============================================================================
# resolve_kb_scope
# =============================================================================

class TestResolveKbScope:
    @pytest.mark.asyncio
    async def test_no_requested_returns_full_scope_sorted(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch.object(mod.permission_service, "list_accessible_kb_ids", new=AsyncMock(return_value=["kb-2", "kb-1", "kb-3"])):
            ids = await mod.permission_service.resolve_kb_scope(Principal.user("u-1"), "ws-1", requested=None)
            assert ids == ["kb-1", "kb-2", "kb-3"]

    @pytest.mark.asyncio
    async def test_requested_intersects_with_scope(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch.object(mod.permission_service, "list_accessible_kb_ids", new=AsyncMock(return_value=["kb-1", "kb-2"])):
            ids = await mod.permission_service.resolve_kb_scope(Principal.user("u-1"), "ws-1", requested=["kb-2", "kb-3"])
            assert ids == ["kb-2"]

    @pytest.mark.asyncio
    async def test_empty_intersection_returns_empty(self):
        from sage.modules.knowledge.services import permission_service as mod

        with patch.object(mod.permission_service, "list_accessible_kb_ids", new=AsyncMock(return_value=["kb-1"])):
            ids = await mod.permission_service.resolve_kb_scope(Principal.user("u-1"), "ws-1", requested=["kb-99"])
            assert ids == []
