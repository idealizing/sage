"""Test permission service"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


class TestPermissionService:
    """Test permission service"""

    @pytest.mark.asyncio
    async def test_get_user_workspace_role_correct_params(self):
        """Test that SQL parameters are in correct order"""
        from sage.modules.knowledge.services.permission_service import PermissionService

        # Mock the database pool
        mock_conn = AsyncMock()
        mock_result = AsyncMock()
        mock_result.fetchone = AsyncMock(return_value=("owner",))
        mock_conn.execute = AsyncMock(return_value=mock_result)

        with patch('sage.modules.knowledge.services.permission_service.pool') as mock_pool:
            mock_pool.connection = MagicMock()
            mock_pool.connection.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_pool.connection.return_value.__aexit__ = AsyncMock(return_value=None)

            service = PermissionService()
            result = await service.get_user_workspace_role(
                "user-123",
                "workspace-456"
            )

            # Check that execute was called with correct parameter order
            call_args = mock_conn.execute.call_args[0][1]
            # Parameters should be (user_id, workspace_id)
            assert "user_id = %s AND workspace_id = %s" in str(call_args) or \
                   call_args[0] == "user-123" and call_args[1] == "workspace-456"

    @pytest.mark.asyncio
    async def test_workspace_member_not_auto_access_all_kb(self):
        """Test that workspace member needs explicit KB access"""
        from sage.modules.knowledge.services.permission_service import PermissionService

        # Test that a regular member doesn't automatically get access to all KBs
        # The service should check knowledge_base_members table for explicit access

        with patch('sage.modules.knowledge.services.permission_service.pool') as mock_pool:
            mock_conn = AsyncMock()

            # First call: workspace role query returns 'member' (not owner/admin)
            # Second call: kb member query returns None (no explicit access)
            mock_result1 = MagicMock()
            mock_result1.fetchone = AsyncMock(return_value=("member",))

            mock_result2 = MagicMock()
            mock_result2.fetchone = AsyncMock(return_value=None)

            mock_conn.execute = AsyncMock(side_effect=[mock_result1, mock_result2])
            mock_pool.connection = MagicMock()
            mock_pool.connection.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_pool.connection.return_value.__aexit__ = AsyncMock(return_value=None)

            service = PermissionService()
            role = await service.get_user_knowledge_base_role(
                "user-123",
                "kb-456"
            )

            # Member without explicit KB access should get None
            assert role is None, "Workspace member should not auto-get KB access"

    @pytest.mark.asyncio
    async def test_owner_has_full_access(self):
        """Test that owner has full access"""
        from sage.modules.knowledge.services.permission_service import PermissionService

        with patch('sage.modules.knowledge.services.permission_service.pool') as mock_pool:
            mock_conn = AsyncMock()

            # Owner/admin gets access
            mock_result = MagicMock()
            mock_result.fetchone = AsyncMock(return_value=("owner",))

            mock_conn.execute = AsyncMock(return_value=mock_result)
            mock_pool.connection = MagicMock()
            mock_pool.connection.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_pool.connection.return_value.__aexit__ = AsyncMock(return_value=None)

            service = PermissionService()
            can_access = await service.can_access_workspace(
                "user-123",
                "workspace-456"
            )

            assert can_access is True


class TestTenantIsolation:
    """Test tenant isolation"""

    @pytest.mark.asyncio
    async def test_user_cannot_access_other_workspace(self):
        """Test that user cannot access workspace they don't belong to"""
        from sage.modules.knowledge.services.permission_service import PermissionService

        with patch('sage.modules.knowledge.services.permission_service.pool') as mock_pool:
            mock_conn = AsyncMock()

            # User not in this workspace
            mock_result = MagicMock()
            mock_result.fetchone = AsyncMock(return_value=None)

            mock_conn.execute = AsyncMock(return_value=mock_result)
            mock_pool.connection = MagicMock()
            mock_pool.connection.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_pool.connection.return_value.__aexit__ = AsyncMock(return_value=None)

            service = PermissionService()
            role = await service.get_user_workspace_role(
                "user-123",
                "workspace-456"
            )

            assert role is None

    @pytest.mark.asyncio
    async def test_user_cannot_access_other_kb(self):
        """Test that user cannot access KB they don't have access to"""
        from sage.modules.knowledge.services.permission_service import PermissionService

        with patch('sage.modules.knowledge.services.permission_service.pool') as mock_pool:
            mock_conn = AsyncMock()

            # No workspace role OR no KB role
            mock_result1 = MagicMock()
            mock_result1.fetchone = AsyncMock(return_value=None)

            mock_result2 = MagicMock()
            mock_result2.fetchone = AsyncMock(return_value=None)

            mock_conn.execute = AsyncMock(side_effect=[mock_result1, mock_result2])
            mock_pool.connection = MagicMock()
            mock_pool.connection.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_pool.connection.return_value.__aexit__ = AsyncMock(return_value=None)

            service = PermissionService()
            can_access = await service.can_access_knowledge_base(
                "user-123",
                "kb-456"
            )

            assert can_access is False