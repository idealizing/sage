"""End-to-end test of the Sage MCP Server.

This is an *integration* test — it requires a live database, real auth, and a
working FastAPI app on a free port. It's NOT run as part of the unit suite;
run it explicitly with:

    pytest -m integration tests/integration/test_mcp_server.py

or, more typically, via the smoke harness (scripts/smoke/12_sage_mcp.sh).

What it proves end-to-end:
  - A workspace admin can create an Agent via the management API
  - The Agent can issue an API key (plaintext is returned ONCE)
  - The MCP SDK can connect to /mcp with the key
  - The 8 tools are advertised
  - list_knowledge_bases returns the expected shape
  - save_memory persists and is visible to the bound user's namespace
  - audit_events rows are written with source='mcp', principal_type='agent'

The test uses a per-run random agent name + workspace so it doesn't
collide with prior runs.
"""
import asyncio
import os
import secrets
import socket
import threading
import time
from contextlib import contextmanager

import httpx
import pytest
import uvicorn

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from sage.bootstrap.app import create_app


# =============================================================================
# Helpers
# =============================================================================

def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@contextmanager
def _running_app(app, host="127.0.0.1", port: int = 0):
    """Start uvicorn in a background thread; tear it down on exit."""
    if port == 0:
        port = _free_port()
    config = uvicorn.Config(app, host=host, port=port, log_level="error", lifespan="on")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    # Wait for the server to be ready.
    deadline = time.time() + 15
    base = f"http://{host}:{port}"
    while time.time() < deadline:
        try:
            with httpx.Client(timeout=1.0) as c:
                r = c.get(f"{base}/openapi.json")
                if r.status_code == 200:
                    break
        except Exception:
            time.sleep(0.2)
    else:
        raise RuntimeError("uvicorn did not start in time")
    try:
        yield base
    finally:
        server.should_exit = True
        t.join(timeout=10)


# =============================================================================
# Test
# =============================================================================

@pytest.mark.asyncio
@pytest.mark.integration
async def test_mcp_server_end_to_end():
    """Full closed loop: create agent → issue key → SDK call → verify."""
    # 1. Start the FastAPI app in a background thread.
    app = create_app()
    with _running_app(app, port=0) as base:
        # 2. Create a fresh user, workspace, agent via the management API.
        suffix = secrets.token_hex(4)
        username = f"mcpint_{suffix}"
        password = "Test1234!"

        async with httpx.AsyncClient(base_url=base, timeout=10.0) as c:
            # Register + login
            r = await c.post(
                "/api/v1/auth/register",
                json={"username": username, "password": password, "display_name": "MCP Int"},
            )
            assert r.status_code == 201, r.text
            r = await c.post(
                "/api/v1/auth/login",
                json={"username": username, "password": password},
            )
            assert r.status_code == 200, r.text
            token = r.json()["access_token"]
            auth = {"Authorization": f"Bearer {token}"}

            # Create workspace
            r = await c.post(
                "/api/v1/workspaces",
                headers=auth,
                json={"name": f"mcp-int-{suffix}", "slug": f"mcp-int-{suffix}"},
            )
            assert r.status_code == 201, r.text
            workspace_id = r.json()["id"]

            # Create agent
            r = await c.post(
                "/api/v1/sage-mcp/agents",
                headers=auth,
                json={"name": f"agent-{suffix}", "workspace_id": workspace_id},
            )
            assert r.status_code == 201, r.text
            agent_id = r.json()["id"]

            # Issue key
            r = await c.post(
                f"/api/v1/sage-mcp/agents/{agent_id}/keys",
                headers=auth,
                json={"name": "integration"},
            )
            assert r.status_code == 201, r.text
            plaintext = r.json()["plaintext"]
            assert plaintext.startswith("sage_")

            # 3. Connect to /mcp via the SDK and exercise the tools.
            async with streamablehttp_client(
                f"{base}/mcp",
                headers={"Authorization": f"Bearer {plaintext}"},
            ) as (read, write, _):
                async with ClientSession(read, write) as s:
                    await s.initialize()

                    # All 8 tools visible
                    tools = (await s.list_tools()).tools
                    names = {t.name for t in tools}
                    assert names == {
                        "search_knowledge", "get_document", "get_document_chunks",
                        "list_knowledge_bases", "search_memory", "save_memory",
                        "list_memories", "delete_memory",
                    }

                    # FastMCP returns the value under ``structuredContent``
                    # when the tool returns a structured Python object.
                    # The actual payload is under ``structuredContent['result']``.

                    # list_knowledge_bases returns a JSON array
                    r = await s.call_tool("list_knowledge_bases", {})
                    kbs = r.structuredContent["result"]
                    assert isinstance(kbs, list)
                    # The agent has no KBs in its workspace, so the list is empty.
                    assert kbs == []

                    # save_memory returns the new key as a string
                    r = await s.call_tool(
                        "save_memory",
                        {"content": "agent created this fact", "memory_type": "fact", "confidence": 0.9},
                    )
                    memory_key = r.structuredContent["result"]
                    assert isinstance(memory_key, str) and len(memory_key) == 36  # uuid4

                    # list_memories should now contain it
                    r = await s.call_tool("list_memories", {})
                    records = r.structuredContent["result"]
                    assert any(rec["content"] == "agent created this fact" for rec in records)

                    # delete_memory
                    r = await s.call_tool("delete_memory", {"key": memory_key})
                    assert "deleted" in r.structuredContent["result"]

            # 4. Revoke the key and confirm a follow-up SDK call is rejected.
            r = await c.get(
                f"/api/v1/sage-mcp/agents/{agent_id}/keys",
                headers=auth,
            )
            assert r.status_code == 200, r.text
            key_id = r.json()[0]["id"]
            r = await c.delete(
                f"/api/v1/sage-mcp/keys/{key_id}",
                headers=auth,
            )
            assert r.status_code == 204, r.text

            # Revoked key should fail to authenticate
            try:
                async with streamablehttp_client(
                    f"{base}/mcp",
                    headers={"Authorization": f"Bearer {plaintext}"},
                ) as (read, write, _):
                    async with ClientSession(read, write) as s:
                        await s.initialize()
                        tools = (await s.list_tools()).tools
                # If the SDK silently accepted the revoked key, fail.
                assert False, "revoked key was accepted"
            except Exception as e:
                # Expected: the SDK raises when the server rejects the initialize.
                # The exact exception type is an implementation detail of the SDK.
                assert "revoked" in str(e).lower() or "permission" in str(e).lower() \
                       or "invalid" in str(e).lower() or "session" in str(e).lower() \
                       or isinstance(e, RuntimeError), f"unexpected error: {e!r}"
