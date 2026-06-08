import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from contextlib import asynccontextmanager
import os
import sys

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 1. 必须在最顶部加载环境变量，确保后续导入的 Service 能读取到配置
load_dotenv()

# 2. 导入路由模块
from api.v1.oss import router as oss_router
from api.v1.chat import router as chat_router
from api.v1.mcp_servers import router as mcp_router
from api.v1.memory_viz import router as memory_viz_router
from api.v1.sessions import router as sessions_router
from api.v1 import router as api_v1_router  # 认证和工作空间 API
from api.v1.documents import router as documents_router  # 文档管理 API
from db.connection import pool
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# MCP
from agents.mcp.mcp_config import init_mcp_storage
from agents.mcp.mcp_manager import mcp_manager

# Memory
from agents.memory import init_store, close_store

# RAG
from rag.api import router as rag_router
from api.v1.search import router as search_router
from api.v1.chat_rag import router as chat_rag_router
from api.v1.statistics import router as statistics_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("🚀 正在建立异步数据库连接...")
    await pool.open()

    # ✅ 初始化 Checkpointer 表（修复）
    print("📦 正在初始化 Checkpointer...")
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    checkpointer = AsyncPostgresSaver(pool)
    await checkpointer.setup()

    # ✅ 初始化全局记忆存储
    print("🧠 正在初始化记忆存储...")
    await init_store()

    # ✅ 初始化 MCP 存储
    print("🔌 正在初始化 MCP 存储...")
    await init_mcp_storage()

    # ✅ 启动 MCP 管理器（自动启动所有标记为 active 的 MCP）
    print("🔌 正在启动 MCP 管理器...")
    await mcp_manager.start()

    yield

    # ✅ 优雅关闭
    print("🛑 正在关闭服务...")
    await mcp_manager.stop()
    await close_store()
    await pool.close()


def create_app() -> FastAPI:
    """创建 FastAPI 应用程序实例"""

    app = FastAPI(
        title="Sage - 智能助手 API",
        description="基于 LangGraph + FastAPI 的多模态 AI Agent 后端",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan
    )

    # 3. 配置 CORS
    # Note: Cannot use allow_origins=["*"] with allow_credentials=True
    # For production, specify actual allowed origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 4. 安全中间件
    from middleware.security import SecurityMiddleware, RequestLoggingMiddleware
    app.add_middleware(SecurityMiddleware)
    app.add_middleware(RequestLoggingMiddleware)

    # 4. 挂载路由
    app.include_router(api_v1_router, prefix="/api/v1", tags=["认证与工作空间"])
    app.include_router(documents_router, prefix="/api/v1", tags=["文档管理"])
    app.include_router(oss_router, prefix="/api/v1/oss", tags=["对象存储"])
    app.include_router(sessions_router, prefix="/api/v1", tags=["会话管理"])
    app.include_router(chat_router, prefix="/api/v1/chat", tags=["Agent对话"])
    app.include_router(mcp_router, prefix="/api/v1", tags=["MCP管理"])
    app.include_router(memory_viz_router, prefix="/api/v1", tags=["记忆可视化"])
    app.include_router(rag_router, prefix="/api/v1", tags=["RAG知识库"])
    app.include_router(search_router, prefix="/api/v1/rag", tags=["RAG检索"])
    app.include_router(chat_rag_router, prefix="/api/v1", tags=["Chat-RAG"])
    app.include_router(statistics_router, prefix="/api/v1/rag", tags=["统计"])

    # 5. 健康检查接口
    @app.get("/", tags=["健康检查"])
    async def root():
        return {
            "status": "online",
            "message": "Welcome to Sage API",
            "version": "1.0.0"
        }

    # 6. Static files
    app.mount("/static", StaticFiles(directory="static"), name="static")

    @app.get("/admin/{path:path}")
    async def admin_pages(path: str):
        return FileResponse(f"static/admin/{path}")

    return app

# 实例化 app
app = create_app()

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8888, reload=True)