"""Owner-bound personal knowledge and memory tools for external MCP agents.

External clients connect to ``POST /mcp`` with a one-time-issued
``Authorization: Bearer sage_<key>`` credential. The API-key verifier resolves
the Agent and its owner before any tool body can access capability services.

Module layout:
  - ``schemas`` — management API request and response shapes
  - ``auth``    — API-key verification and owner Principal resolution
  - ``api``     — Agent and key management HTTP transport
  - ``server``  — authenticated FastMCP tools at ``/mcp``
  - ``mount``   — ASGI mounting helper for FastAPI
"""
