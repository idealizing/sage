"""Unit tests for the MCP API-key resolver + TokenVerifier."""
import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---- helpers ----

def _wire_pool(mock_pool):
    mock_conn = AsyncMock()
    mock_pool.connection.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_pool.connection.return_value.__aexit__ = AsyncMock(return_value=None)
    return mock_conn


def _fetchone(row):
    cursor = MagicMock()
    cursor.fetchone = AsyncMock(return_value=row)
    return cursor


def _generated_key():
    from sage.modules.mcp_server.auth import generate_api_key
    return generate_api_key()


# =============================================================================
# Key generation
# =============================================================================

class TestKeyGeneration:
    def test_plaintext_shape(self):
        plaintext, key_hash, key_prefix = _generated_key()
        assert plaintext.startswith("sage_")
        assert len(plaintext) == len("sage_") + 32
        assert plaintext.startswith(key_prefix)

    def test_hash_is_sha256_hex(self):
        plaintext, key_hash, _ = _generated_key()
        assert len(key_hash) == 64
        import hashlib
        assert key_hash == hashlib.sha256(plaintext.encode()).hexdigest()

    def test_two_keys_are_independent(self):
        p1, h1, _ = _generated_key()
        p2, h2, _ = _generated_key()
        assert p1 != p2
        assert h1 != h2


# =============================================================================
# lookup_api_key
# =============================================================================

class TestLookupApiKey:
    @pytest.mark.asyncio
    async def test_empty_token_rejected(self):
        from sage.modules.mcp_server.auth import lookup_api_key
        assert await lookup_api_key("") is None
        assert await lookup_api_key(None) is None

    @pytest.mark.asyncio
    async def test_wrong_prefix_rejected(self):
        from sage.modules.mcp_server.auth import lookup_api_key
        assert await lookup_api_key("notsage_xxx") is None

    @pytest.mark.asyncio
    async def test_unknown_key_returns_none(self):
        from sage.modules.mcp_server.auth import lookup_api_key
        plaintext, _, _ = _generated_key()
        with patch("sage.modules.mcp_server.auth.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone(None))
            assert await lookup_api_key(plaintext) is None

    @pytest.mark.asyncio
    async def test_revoked_key_returns_none(self):
        from sage.modules.mcp_server.auth import lookup_api_key
        plaintext, _, _ = _generated_key()
        revoked_at = datetime(2026, 1, 1)
        with patch("sage.modules.mcp_server.auth.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone(
                ("a-1", "active", "ws-1", "u-1", None, revoked_at)
            ))
            assert await lookup_api_key(plaintext) is None

    @pytest.mark.asyncio
    async def test_expired_key_returns_none(self):
        from sage.modules.mcp_server.auth import lookup_api_key
        plaintext, _, _ = _generated_key()
        past = datetime.utcnow() - timedelta(days=1)
        with patch("sage.modules.mcp_server.auth.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone(
                ("a-1", "active", "ws-1", "u-1", past, None)
            ))
            assert await lookup_api_key(plaintext) is None

    @pytest.mark.asyncio
    async def test_suspended_agent_returns_none(self):
        from sage.modules.mcp_server.auth import lookup_api_key
        plaintext, _, _ = _generated_key()
        with patch("sage.modules.mcp_server.auth.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone(
                ("a-1", "suspended", "ws-1", "u-1", None, None)
            ))
            assert await lookup_api_key(plaintext) is None

    @pytest.mark.asyncio
    async def test_happy_path_returns_info_dict(self):
        from sage.modules.mcp_server.auth import lookup_api_key
        plaintext, _, _ = _generated_key()
        with patch("sage.modules.mcp_server.auth.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone(
                ("a-1", "active", "ws-1", "u-1", None, None)
            ))
            info = await lookup_api_key(plaintext)
        assert info == {
            "agent_id": "a-1",
            "owner_user_id": "u-1",
            "workspace_id": "ws-1",
            "agent_status": "active",
        }


# =============================================================================
# SageApiKeyVerifier
# =============================================================================

class TestSageApiKeyVerifier:
    @pytest.mark.asyncio
    async def test_invalid_key_returns_none(self):
        from sage.modules.mcp_server.auth import SageApiKeyVerifier
        v = SageApiKeyVerifier()
        with patch("sage.modules.mcp_server.auth.lookup_api_key",
                   new=AsyncMock(return_value=None)) as lookup:
            assert await v.verify_token("sage_bogus") is None
            lookup.assert_awaited_once_with("sage_bogus")

    @pytest.mark.asyncio
    async def test_valid_key_returns_access_token(self):
        from sage.modules.mcp_server.auth import SageApiKeyVerifier
        v = SageApiKeyVerifier()
        with patch("sage.modules.mcp_server.auth.lookup_api_key",
                   new=AsyncMock(return_value={
                       "agent_id": "a-1",
                       "owner_user_id": "u-1",
                       "workspace_id": "ws-1",
                       "agent_status": "active",
                   })), \
             patch("sage.modules.mcp_server.auth.asyncio.create_task"):
            token = await v.verify_token("sage_xxx")
        assert token is not None
        assert token.client_id == "a-1"
        assert token.token == "sage_xxx"


# =============================================================================
# principal_for_tool_body
# =============================================================================

class TestPrincipalForToolBody:
    @pytest.mark.asyncio
    async def test_no_token_returns_none(self):
        from sage.modules.mcp_server.auth import principal_for_tool_body
        assert await principal_for_tool_body(None) is None

    @pytest.mark.asyncio
    async def test_valid_token_returns_principal(self):
        from sage.modules.mcp_server.auth import principal_for_tool_body, _agent_info_cache
        # Clear cache for hermetic test
        _agent_info_cache.clear()

        class _AT:
            client_id = "a-1"
            token = "sage_xxx"
            scopes = []

        with patch("sage.modules.mcp_server.auth.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone(
                ("u-1", "ws-1", "active")
            ))
            p = await principal_for_tool_body(_AT())
        assert p is not None
        assert p.type == "agent"
        assert p.user_id == "u-1"
        assert p.agent_id == "a-1"
        assert p.source == "mcp"

    @pytest.mark.asyncio
    async def test_inactive_agent_returns_none(self):
        from sage.modules.mcp_server.auth import principal_for_tool_body, _agent_info_cache
        _agent_info_cache.clear()

        class _AT:
            client_id = "a-1"

        with patch("sage.modules.mcp_server.auth.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone(
                ("u-1", "ws-1", "suspended")
            ))
            assert await principal_for_tool_body(_AT()) is None
