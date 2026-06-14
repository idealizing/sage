"""Sage MCP Server — exposes Sage Knowledge & Memory as MCP tools for external agents.

This module is the **outbound** leg of Sage-as-platform: an external Agent
(Codex, Claude, or any MCP client) calls ``POST /mcp`` with an
``Authorization: Bearer sage_<key>`` header and invokes the 8 registered
tools.

Module layout:
  - ``models``    — SQLAlchemy models (mirror the stage10 migration)
  - ``schemas``   — Pydantic request/response shapes (management API)
  - ``auth``      — ``resolve_principal_from_headers`` (called from inside
                    each tool body, NOT an ASGI middleware — see ADR in plan)
  - ``api``       — Management API (create/list/revoke agents and keys)
  - ``server``    — ``FastMCP("sage", streamable_http_path="/")`` with 8 tools
  - ``mount``     — ``build_mcp_subapp()`` for ASGI mounting on FastAPI
"""
