"""FastAPI application factory and lifecycle."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from sage.core.database import pool
from sage.core.middleware import RequestLoggingMiddleware, SecurityMiddleware
from sage.core.settings import settings
from sage.integrations.oss.api import router as oss_router
from sage.modules.auth.api import router as auth_router
from sage.modules.conversations.api import router as chat_router
from sage.modules.conversations.sessions_api import router as sessions_router
from sage.modules.knowledge.documents_api import router as documents_router
from sage.modules.knowledge.knowledge_bases_api import router as knowledge_bases_router
from sage.modules.knowledge.search_api import router as search_router
from sage.modules.knowledge.statistics_api import router as statistics_router
from sage.modules.mcp.mcp_config import init_mcp_storage
from sage.modules.mcp.mcp_manager import mcp_manager
from sage.modules.mcp.servers_api import router as mcp_router
from sage.modules.mcp_server.api import router as sage_mcp_router
from sage.modules.mcp_server.mount import build_mcp_subapp
from sage.modules.memory.api import router as memory_router
from sage.modules.memory.memories_api import router as memories_router
from sage.modules.memory import close_store, init_store
from sage.modules.workspaces.api import router as workspaces_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    await pool.open()
    # Session history lives in chat_messages via message_store.
    # Legacy checkpoints/checkpoint_blobs/checkpoint_writes tables are unused
    # since rc.1; `core/checkpoint.py` is dead code pending migration cleanup.
    await init_store()
    await init_mcp_storage()
    await mcp_manager.start()
    # The Sage MCP Server's streamable-HTTP session manager needs an active
    # anyio task group to dispatch tool calls. FastMCP exposes ``run()``
    # as an async context manager; we drive it from the parent app's lifespan
    # because sub-app lifespans are not triggered by FastAPI's mount().
    from sage.modules.mcp_server.server import mcp as _sage_mcp
    async with _sage_mcp._session_manager.run():
        try:
            yield
        finally:
            await mcp_manager.stop()
            await close_store()
            await pool.close()


def create_app() -> FastAPI:
    logging.basicConfig(
        level=logging.DEBUG if settings.debug else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    app = FastAPI(
        title="Sage - 智能助手 API",
        description="基于 LangGraph + FastAPI 的多模态 AI Agent 后端",
        version=settings.version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SecurityMiddleware)
    app.add_middleware(RequestLoggingMiddleware)

    for router in (
        auth_router,
        workspaces_router,
        knowledge_bases_router,
        documents_router,
        sessions_router,
        mcp_router,
        memories_router,
        memory_router,
        sage_mcp_router,
    ):
        app.include_router(router, prefix="/api/v1")

    app.include_router(chat_router, prefix="/api/v1/chat", tags=["Agent对话"])
    app.include_router(oss_router, prefix="/api/v1/oss", tags=["对象存储"])
    app.include_router(search_router, prefix="/api/v1/rag", tags=["RAG检索"])
    app.include_router(statistics_router, prefix="/api/v1/rag", tags=["统计"])

    # Sage MCP Server — exposes Knowledge & Memory as MCP tools at /mcp.
    # External agents connect here with ``Authorization: Bearer sage_xxx``.
    # The protocol endpoint is mounted as a sub-app at the FastAPI root; the
    # sub-app's inner route is at /mcp (see ``mcp_server/server.py``).
    app.mount("/", build_mcp_subapp())

    @app.get("/", tags=["健康检查"])
    async def root():
        return {"status": "online", "message": "Welcome to Sage API", "version": settings.version}

    return app


app = create_app()