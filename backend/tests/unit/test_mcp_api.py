"""Tests for the mcp_server management API.

We exercise the endpoint functions directly (no TestClient/ASGI) by
patching the pool and the auth/permission dependencies. Each call uses
the real ``current_user`` → ``Principal`` derivation path.
"""
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from sage.modules.knowledge.services.principal import Principal


def _wire_pool(mock_pool):
    mock_conn = AsyncMock()
    mock_pool.connection.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_pool.connection.return_value.__aexit__ = AsyncMock(return_value=None)
    return mock_conn


def _user_dict(user_id):
    return {"id": user_id, "username": "alice", "display_name": "Alice", "status": "active"}


# =============================================================================
# create_agent
# =============================================================================

class TestCreateAgent:
    @pytest.mark.asyncio
    async def test_non_admin_workspace_returns_403(self):
        from sage.modules.mcp_server import api as mcp_api
        from sage.modules.mcp_server.schemas import AgentCreate

        principal = Principal.user(str(uuid4()))
        ws_id = str(uuid4())
        with patch("sage.modules.mcp_server.api.permission_service") as perms:
            perms.check_workspace_access = AsyncMock(return_value=False)
            with pytest.raises(Exception) as exc:
                await mcp_api.create_agent(
                    AgentCreate(name="x", workspace_id=ws_id),
                    principal=principal,
                )
            assert "403" in str(exc.value) or "admin" in str(exc.value).lower()

    @pytest.mark.asyncio
    async def test_happy_path_inserts_row(self):
        from sage.modules.mcp_server import api as mcp_api
        from sage.modules.mcp_server.schemas import AgentCreate

        principal = Principal.user(str(uuid4()))
        ws_id = str(uuid4())
        agent_id = uuid4()
        now = datetime(2026, 6, 14)
        cols = ["id", "name", "description", "owner_user_id", "workspace_id",
                "allowed_kb_ids", "status", "created_at", "updated_at"]
        row = (agent_id, "agent-1", None, principal.user_id, ws_id, None,
               "active", now, now)

        with patch("sage.modules.mcp_server.api.permission_service") as perms, \
             patch("sage.modules.mcp_server.api.pool") as mock_pool:
            perms.check_workspace_access = AsyncMock(return_value=True)
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=MagicMock(fetchone=AsyncMock(return_value=row)))
            resp = await mcp_api.create_agent(
                AgentCreate(name="agent-1", workspace_id=ws_id),
                principal=principal,
            )
        assert resp.id == agent_id
        assert resp.name == "agent-1"
        assert resp.status == "active"

    @pytest.mark.asyncio
    async def test_duplicate_name_returns_409(self):
        from sage.modules.mcp_server import api as mcp_api
        from sage.modules.mcp_server.schemas import AgentCreate

        principal = Principal.user(str(uuid4()))
        with patch("sage.modules.mcp_server.api.permission_service") as perms, \
             patch("sage.modules.mcp_server.api.pool") as mock_pool:
            perms.check_workspace_access = AsyncMock(return_value=True)
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(side_effect=Exception("duplicate key violates uq_agents_workspace_name"))
            with pytest.raises(Exception) as exc:
                await mcp_api.create_agent(
                    AgentCreate(name="dup", workspace_id=str(uuid4())),
                    principal=principal,
                )
            assert "409" in str(exc.value) or "exists" in str(exc.value).lower()


# =============================================================================
# list_agents
# =============================================================================

class TestListAgents:
    @pytest.mark.asyncio
    async def test_returns_agents_in_workspace(self):
        from sage.modules.mcp_server import api as mcp_api
        principal = Principal.user(str(uuid4()))
        ws_id = str(uuid4())
        with patch("sage.modules.mcp_server.api.permission_service") as perms, \
             patch("sage.modules.mcp_server.api.pool") as mock_pool:
            perms.check_workspace_access = AsyncMock(return_value=True)
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=MagicMock(fetchall=AsyncMock(return_value=[])))
            resp = await mcp_api.list_agents(workspace_id=ws_id, principal=principal)
        assert resp == []


# =============================================================================
# get_agent
# =============================================================================

class TestGetAgent:
    @pytest.mark.asyncio
    async def test_not_found_returns_404(self):
        from sage.modules.mcp_server import api as mcp_api
        with patch("sage.modules.mcp_server.api.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=MagicMock(fetchone=AsyncMock(return_value=None)))
            with pytest.raises(Exception) as exc:
                await mcp_api.get_agent(agent_id=str(uuid4()),
                                        principal=Principal.user(str(uuid4())))
            assert "404" in str(exc.value)

    @pytest.mark.asyncio
    async def test_non_admin_returns_403(self):
        from sage.modules.mcp_server import api as mcp_api
        agent_id = str(uuid4())
        ws_id = str(uuid4())
        now = datetime(2026, 6, 14)
        # 9-tuple required by _row_to_agent_response
        agent_row = (uuid4(), "a1", None, str(uuid4()), ws_id, None,
                     "active", now, now)
        with patch("sage.modules.mcp_server.api.pool") as mock_pool, \
             patch("sage.modules.mcp_server.api.permission_service") as perms:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=MagicMock(fetchone=AsyncMock(return_value=agent_row)))
            perms.check_workspace_access = AsyncMock(return_value=False)
            with pytest.raises(Exception) as exc:
                await mcp_api.get_agent(agent_id=agent_id,
                                        principal=Principal.user(str(uuid4())))
            assert "403" in str(exc.value) or "admin" in str(exc.value).lower()

    @pytest.mark.asyncio
    async def test_happy_path_returns_detail_with_keys(self):
        from sage.modules.mcp_server import api as mcp_api
        principal = Principal.user(str(uuid4()))
        ws_id = str(uuid4())
        agent_id = uuid4()
        now = datetime(2026, 6, 14)
        agent_cols = ["id", "name", "description", "owner_user_id", "workspace_id",
                      "allowed_kb_ids", "status", "created_at", "updated_at"]
        agent_row = (agent_id, "a1", None, principal.user_id, ws_id, None,
                     "active", now, now)
        key_cols = ["id", "name", "key_prefix", "created_at",
                    "last_used_at", "expires_at", "revoked_at"]
        key_row = (uuid4(), "k1", "sage_abc1234", now, None, None, None)

        with patch("sage.modules.mcp_server.api.permission_service") as perms, \
             patch("sage.modules.mcp_server.api.pool") as mock_pool:
            perms.check_workspace_access = AsyncMock(return_value=True)
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(side_effect=[
                MagicMock(fetchone=AsyncMock(return_value=agent_row)),
                MagicMock(fetchall=AsyncMock(return_value=[key_row])),
            ])
            resp = await mcp_api.get_agent(agent_id=str(agent_id), principal=principal)
        assert resp.id == agent_id
        assert resp.name == "a1"
        assert len(resp.keys) == 1
        assert resp.keys[0].name == "k1"
        assert resp.keys[0].key_prefix == "sage_abc1234"
        # No plaintext on the list path
        assert not hasattr(resp.keys[0], "plaintext")


# =============================================================================
# update_agent
# =============================================================================

class TestUpdateAgent:
    @pytest.mark.asyncio
    async def test_empty_payload_returns_400(self):
        from sage.modules.mcp_server import api as mcp_api
        from sage.modules.mcp_server.schemas import AgentUpdate
        with pytest.raises(Exception) as exc:
            await mcp_api.update_agent(
                agent_id=str(uuid4()),
                payload=AgentUpdate(),
                principal=Principal.user(str(uuid4())),
            )
        assert "400" in str(exc.value) or "no fields" in str(exc.value).lower()

    @pytest.mark.asyncio
    async def test_not_found_returns_404(self):
        from sage.modules.mcp_server import api as mcp_api
        from sage.modules.mcp_server.schemas import AgentUpdate
        with patch("sage.modules.mcp_server.api.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=MagicMock(fetchone=AsyncMock(return_value=None)))
            with pytest.raises(Exception) as exc:
                await mcp_api.update_agent(
                    agent_id=str(uuid4()),
                    payload=AgentUpdate(name="x"),
                    principal=Principal.user(str(uuid4())),
                )
            assert "404" in str(exc.value)

    @pytest.mark.asyncio
    async def test_happy_path_updates_name(self):
        from sage.modules.mcp_server import api as mcp_api
        from sage.modules.mcp_server.schemas import AgentUpdate
        principal = Principal.user(str(uuid4()))
        ws_id = str(uuid4())
        agent_id = uuid4()
        now = datetime(2026, 6, 14)
        cols = ["id", "name", "description", "owner_user_id", "workspace_id",
                "allowed_kb_ids", "status", "created_at", "updated_at"]
        row = (agent_id, "renamed", None, principal.user_id, ws_id, None,
               "active", now, now)
        with patch("sage.modules.mcp_server.api.permission_service") as perms, \
             patch("sage.modules.mcp_server.api.pool") as mock_pool:
            perms.check_workspace_access = AsyncMock(return_value=True)
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(side_effect=[
                MagicMock(fetchone=AsyncMock(return_value=(ws_id,))),
                MagicMock(fetchone=AsyncMock(return_value=row)),
            ])
            resp = await mcp_api.update_agent(
                agent_id=str(agent_id),
                payload=AgentUpdate(name="renamed"),
                principal=principal,
            )
        assert resp.name == "renamed"


# =============================================================================
# delete_agent
# =============================================================================

class TestDeleteAgent:
    @pytest.mark.asyncio
    async def test_soft_delete_suspends_and_revokes_keys(self):
        from sage.modules.mcp_server import api as mcp_api
        principal = Principal.user(str(uuid4()))
        ws_id = str(uuid4())
        with patch("sage.modules.mcp_server.api.permission_service") as perms, \
             patch("sage.modules.mcp_server.api.pool") as mock_pool:
            perms.check_workspace_access = AsyncMock(return_value=True)
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(side_effect=[
                MagicMock(fetchone=AsyncMock(return_value=(ws_id,))),
                MagicMock(fetchone=AsyncMock(return_value=None)),  # UPDATE
                MagicMock(fetchone=AsyncMock(return_value=None)),  # UPDATE keys
            ])
            await mcp_api.delete_agent(agent_id=str(uuid4()), principal=principal)
            # Two UPDATE statements were issued (suspend agent + revoke keys)
            assert mock_conn.execute.await_count == 3


# =============================================================================
# create_key
# =============================================================================

class TestCreateKey:
    @pytest.mark.asyncio
    async def test_suspended_agent_returns_409(self):
        from sage.modules.mcp_server import api as mcp_api
        from sage.modules.mcp_server.schemas import AgentKeyCreate
        with patch("sage.modules.mcp_server.api.permission_service") as perms, \
             patch("sage.modules.mcp_server.api.pool") as mock_pool:
            perms.check_workspace_access = AsyncMock(return_value=True)
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=MagicMock(
                fetchone=AsyncMock(return_value=(str(uuid4()), "suspended")))
            )
            with pytest.raises(Exception) as exc:
                await mcp_api.create_key(
                    agent_id=str(uuid4()),
                    payload=AgentKeyCreate(name="k1"),
                    principal=Principal.user(str(uuid4())),
                )
            assert "409" in str(exc.value) or "suspended" in str(exc.value).lower()

    @pytest.mark.asyncio
    async def test_happy_path_returns_plaintext(self):
        from sage.modules.mcp_server import api as mcp_api
        from sage.modules.mcp_server.schemas import AgentKeyCreate
        principal = Principal.user(str(uuid4()))
        ws_id = str(uuid4())
        key_id = uuid4()
        now = datetime(2026, 6, 14)
        # 1st call: SELECT existing agent (workspace_id, status)
        # 2nd call: INSERT key → RETURNING (id, name, key_prefix, created_at)
        agent_row = (ws_id, "active")
        insert_returning = (key_id, "k1", "sage_xxxx", now)
        with patch("sage.modules.mcp_server.api.permission_service") as perms, \
             patch("sage.modules.mcp_server.api.pool") as mock_pool:
            perms.check_workspace_access = AsyncMock(return_value=True)
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(side_effect=[
                MagicMock(fetchone=AsyncMock(return_value=agent_row)),
                MagicMock(fetchone=AsyncMock(return_value=insert_returning)),
            ])
            resp = await mcp_api.create_key(
                agent_id=str(uuid4()),
                payload=AgentKeyCreate(name="k1"),
                principal=principal,
            )
        assert resp.id == key_id
        assert resp.name == "k1"
        assert resp.key_prefix == "sage_xxxx"
        assert resp.plaintext.startswith("sage_")
        # The INSERT was issued with the SHA-256 hash, not the plaintext
        insert_call = mock_conn.execute.await_args_list[-1]
        insert_args = insert_call[0]
        # Params tuple: (key_id, agent_id, key_hash, key_prefix, name) — key_hash is index 2
        key_hash_arg = insert_args[1][2]
        assert key_hash_arg != resp.plaintext
        assert len(key_hash_arg) == 64  # SHA-256 hex


# =============================================================================
# revoke_key
# =============================================================================

class TestRevokeKey:
    @pytest.mark.asyncio
    async def test_not_found_returns_404(self):
        from sage.modules.mcp_server import api as mcp_api
        with patch("sage.modules.mcp_server.api.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=MagicMock(fetchone=AsyncMock(return_value=None)))
            with pytest.raises(Exception) as exc:
                await mcp_api.revoke_key(key_id=str(uuid4()),
                                          principal=Principal.user(str(uuid4())))
            assert "404" in str(exc.value)

    @pytest.mark.asyncio
    async def test_happy_path_marks_revoked(self):
        from sage.modules.mcp_server import api as mcp_api
        ws_id = str(uuid4())
        with patch("sage.modules.mcp_server.api.permission_service") as perms, \
             patch("sage.modules.mcp_server.api.pool") as mock_pool:
            perms.check_workspace_access = AsyncMock(return_value=True)
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(side_effect=[
                MagicMock(fetchone=AsyncMock(return_value=(ws_id,))),
                MagicMock(fetchone=AsyncMock(return_value=None)),  # UPDATE
            ])
            await mcp_api.revoke_key(key_id=str(uuid4()),
                                      principal=Principal.user(str(uuid4())))
            assert mock_conn.execute.await_count == 2
