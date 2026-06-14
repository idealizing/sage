"""Unit tests for ``GET /api/v1/sage-mcp/config`` (P1 #5).

Covers:
  - configured=True (MCP_PUBLIC_URL set): returns the configured URL, no warning header
  - configured=False: returns Host-derived fallback + warning header + mcp_url_configured=false
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sage.modules.mcp_server.api import router


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


class TestMcpConfig:
    def test_configured_returns_configured_url(self, client):
        with patch("sage.modules.mcp_server.api.settings") as mock_settings:
            mock_settings.mcp_public_url = "https://sage.example.com"
            r = client.get("/sage-mcp/config")
        assert r.status_code == 200
        body = r.json()
        assert body["mcp_url"] == "https://sage.example.com/mcp"
        assert body["mcp_url_configured"] is True
        assert body["fallback_url"] is None
        # No warning header when configured
        assert "x-mcp-url-warning" not in {k.lower() for k in r.headers}

    def test_unconfigured_returns_fallback_with_warning(self, client):
        with patch("sage.modules.mcp_server.api.settings") as mock_settings:
            mock_settings.mcp_public_url = ""
            r = client.get("/sage-mcp/config", headers={"host": "127.0.0.1:8888"})
        assert r.status_code == 200
        body = r.json()
        assert body["mcp_url_configured"] is False
        assert body["fallback_url"] == "http://127.0.0.1:8888/mcp"
        # X-Mcp-Url-Warning header
        assert r.headers.get("x-mcp-url-warning") == "unconfigured"

    def test_configured_strips_trailing_slash(self, client):
        with patch("sage.modules.mcp_server.api.settings") as mock_settings:
            mock_settings.mcp_public_url = "https://sage.example.com/"
            r = client.get("/sage-mcp/config")
        assert r.json()["mcp_url"] == "https://sage.example.com/mcp"

    def test_response_includes_transport_and_auth(self, client):
        with patch("sage.modules.mcp_server.api.settings") as mock_settings:
            mock_settings.mcp_public_url = "https://sage.example.com"
            r = client.get("/sage-mcp/config")
        body = r.json()
        assert body["transport"] == "streamable-http"
        assert body["authentication"] == "bearer"
        assert body["mcp_path"] == "/mcp"
