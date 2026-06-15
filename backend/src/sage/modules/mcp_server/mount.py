"""ASGI mount helper for the Sage MCP Server.

Wraps the FastMCP sub-app in a Starlette ``Mount`` at the FastAPI root. The
inner FastMCP server is configured with ``streamable_http_path='/mcp'`` (see
``server.py``) so the protocol endpoint resolves at ``/mcp`` on the parent.

The FastMCP session manager needs an active anyio task group to dispatch
requests — without it, ``handle_request`` raises ``RuntimeError: Task group
is not initialized``. We therefore drive ``session_manager.run()`` from the
**parent** FastAPI app's lifespan in ``bootstrap/app.py`` (sub-app lifespans
are not triggered by FastAPI's ``app.mount()``).
"""
from starlette.applications import Starlette
from starlette.routing import Mount

from sage.modules.mcp_server.server import mcp as _mcp_server


def build_mcp_subapp() -> Starlette:
    """Build a Starlette sub-app exposing the MCP protocol.

    Mounted at the FastAPI root; nginx strips the ``/sage`` prefix so the
    Sage API receives ``/mcp`` which matches ``streamable_http_path``.
    External agents connect at ``https://lizhiqi.site/sage/mcp``.
    """
    inner = _mcp_server.streamable_http_app()
    return Starlette(routes=[Mount("/", app=inner)])
