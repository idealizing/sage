"""
MCP 动态进程管理器
- 披露式加载：只缓存工具目录，按需获取实际工具
- 独立进程管理，动态启停
- 健康检查 + 自动重连
- 支持 stdio 和 SSE 两种传输模式
"""
import asyncio
import logging
import os
from typing import Dict, List, Optional
from contextlib import AsyncExitStack
from dataclasses import dataclass

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamablehttp_client
from langchain_mcp_adapters.tools import load_mcp_tools
from langchain_core.tools import BaseTool

from sage.modules.mcp.mcp_config import mcp_config_manager, MCPServerConfig

logger = logging.getLogger(__name__)


@dataclass
class MCPSession:
    """MCP 会话包装器"""
    config: MCPServerConfig
    session: ClientSession
    tools: List[BaseTool]
    # 工具目录缓存：name -> description
    tool_descriptions: Dict[str, str]
    # 重启计数器
    restart_count: int = 0
    last_restart_time: Optional[float] = None


class MCPManager:
    """
    MCP 管理器 - 披露式加载 + 自动重启
    - 启动时加载所有 active MCP
    - 缓存工具目录（名称 + 描述）
    - 按需获取实际工具对象
    - 健康检查 + 自动重启（指数退避）
    """

    # 重启策略配置
    MAX_RESTART_COUNT = 5        # 最大重启次数
    RESTART_BACKOFF_BASE = 2    # 指数退避基数（秒）
    RESTART_BACKOFF_MAX = 300   # 最大退避时间（秒）
    HEALTH_CHECK_INTERVAL = 30  # 健康检查间隔（秒）

    def __init__(self):
        self.sessions: Dict[str, MCPSession] = {}
        self.exit_stacks: Dict[str, AsyncExitStack] = {}
        # 工具名称 -> MCP ID 的映射（用于按名称查找）
        self._tool_name_to_mcp: Dict[str, str] = {}
        self._lock = asyncio.Lock()
        self._health_check_task: Optional[asyncio.Task] = None

    async def start(self):
        """启动管理器，自动启动所有标记为 auto_start 的 MCP"""
        # 使用新方法：获取所有 auto_start=True 且非 inactive 的配置
        auto_start_configs = await mcp_config_manager.get_auto_start_configs()
        logger.info("Starting %d MCP servers...", len(auto_start_configs))

        for config in auto_start_configs:
            try:
                await self.start_server(config.id)
            except Exception as e:
                logger.warning("MCP %s start failed: %s", config.name, e)
                await mcp_config_manager.update_status(config.id, "error", str(e))

        # 启动健康检查任务
        self._health_check_task = asyncio.create_task(self._health_check_loop())
        logger.info("MCP manager started, health check interval %ds", self.HEALTH_CHECK_INTERVAL)

    async def stop(self):
        """停止所有 MCP"""
        if self._health_check_task:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError:
                pass

        for mcp_id in list(self.sessions.keys()):
            await self.stop_server(mcp_id)

    async def start_server(self, mcp_id: str) -> bool:
        """启动单个 MCP Server（支持 stdio 和 SSE 模式）"""
        async with self._lock:
            if mcp_id in self.sessions:
                await self._stop_server_unlocked(mcp_id)

            config = await mcp_config_manager.get(mcp_id)
            if not config:
                raise ValueError(f"MCP 配置 {mcp_id} 不存在")

            await mcp_config_manager.update_status(mcp_id, "connecting")

            try:
                logger.info("Starting MCP: %s (%s)...", config.name, config.transport_type)

                exit_stack = AsyncExitStack()

                # 根据传输类型选择连接方式
                if config.transport_type == "streamable-http":
                    # Streamable HTTP 模式：连接到远程 MCP 服务器
                    if not config.url:
                        raise ValueError("streamable-http 模式需要提供 URL")

                    headers = config.headers or {}
                    logger.info("  Connecting to Streamable HTTP endpoint: %s", config.url)
                    # 增加 60 秒超时
                    transport_context = streamablehttp_client(config.url, headers=headers, timeout=60)
                    transport = await exit_stack.enter_async_context(transport_context)
                    read, write, _ = transport

                elif config.transport_type == "sse":
                    # SSE 模式：连接到远程 MCP 服务器
                    if not config.url:
                        raise ValueError("SSE 模式需要提供 URL")

                    headers = config.headers or {}
                    logger.info("  Connecting to SSE endpoint: %s", config.url)
                    if headers:
                        logger.info("  Using auth headers")
                    # 增加 60 秒超时，防止连接被意外关闭
                    transport_context = sse_client(config.url, headers=headers, timeout=60)
                    transport = await exit_stack.enter_async_context(transport_context)
                    read, write = transport

                else:
                    # stdio 模式：启动本地进程
                    server_params = StdioServerParameters(
                        command=config.command,
                        args=config.args,
                        env={**os.environ, **config.env_vars} if config.env_vars else None
                    )
                    transport_context = stdio_client(server_params)
                    transport = await exit_stack.enter_async_context(transport_context)
                    read, write = transport

                session = await exit_stack.enter_async_context(ClientSession(read, write))
                await session.initialize()

                # 加载工具
                tools = await load_mcp_tools(session)
                logger.info("%s loaded %d tools", config.name, len(tools))

                # 构建工具目录
                tool_descriptions = {}
                for tool in tools:
                    tool_descriptions[tool.name] = tool.description or "无描述"
                    self._tool_name_to_mcp[tool.name] = mcp_id

                # 保存会话
                self.sessions[mcp_id] = MCPSession(
                    config=config,
                    session=session,
                    tools=tools,
                    tool_descriptions=tool_descriptions,
                    restart_count=0,  # 重置重启计数
                    last_restart_time=None
                )
                self.exit_stacks[mcp_id] = exit_stack
                await mcp_config_manager.update_status(mcp_id, "active")

                return True

            except Exception as e:
                logger.error("Failed to start MCP %s: %s", config.name, e)
                await mcp_config_manager.update_status(mcp_id, "error", str(e))
                raise

    async def stop_server(self, mcp_id: str) -> bool:
        """停止单个 MCP Server"""
        async with self._lock:
            return await self._stop_server_unlocked(mcp_id)

    async def _stop_server_unlocked(self, mcp_id: str) -> bool:
        """内部方法：停止 MCP"""
        if mcp_id not in self.sessions:
            return False

        logger.info("Stopping MCP: %s...", mcp_id)

        try:
            # 清理工具名称映射
            session = self.sessions[mcp_id]
            for tool_name in session.tool_descriptions.keys():
                self._tool_name_to_mcp.pop(tool_name, None)

            exit_stack = self.exit_stacks.pop(mcp_id, None)
            if exit_stack:
                await exit_stack.aclose()

            self.sessions.pop(mcp_id, None)
            await mcp_config_manager.update_status(mcp_id, "inactive")

            return True

        except Exception as e:
            logger.warning("Error stopping MCP %s: %s", mcp_id, e)
            return False

    async def restart_server(self, mcp_id: str, reset_count: bool = True) -> bool:
        """重启 MCP Server

        Args:
            mcp_id: MCP 配置 ID
            reset_count: 是否重置重启计数器（手动重启时为 True）
        """
        await self.stop_server(mcp_id)
        result = await self.start_server(mcp_id)

        # 手动重启时重置计数器
        if result and reset_count and mcp_id in self.sessions:
            self.sessions[mcp_id].restart_count = 0
            self.sessions[mcp_id].last_restart_time = None

        return result

    # ==================== 披露式加载核心方法 ====================

    def list_tool_descriptions(self) -> Dict[str, str]:
        """
        返回所有 MCP 工具目录（名称 -> 描述）
        用于 Agent 查询可用工具
        """
        descriptions = {}
        for session in self.sessions.values():
            for name, desc in session.tool_descriptions.items():
                descriptions[name] = desc
        return descriptions

    def get_tool_by_name(self, tool_name: str) -> Optional[BaseTool]:
        """
        按名称获取单个工具对象
        用于 Agent 按需调用
        """
        mcp_id = self._tool_name_to_mcp.get(tool_name)
        if not mcp_id:
            return None

        session = self.sessions.get(mcp_id)
        if not session:
            return None

        for tool in session.tools:
            if tool.name == tool_name:
                return tool

        return None

    def get_mcp_names(self) -> List[str]:
        """返回所有运行中的 MCP 名称列表"""
        return [s.config.name for s in self.sessions.values()]

    def get_all_tools(self) -> List[BaseTool]:
        """返回所有工具（用于需要完整工具列表的场景）"""
        tools = []
        for session in self.sessions.values():
            tools.extend(session.tools)
        return tools

    # ==================== 状态查询 ====================

    def get_server_status(self, mcp_id: str) -> dict:
        """获取单个 MCP 的状态"""
        session = self.sessions.get(mcp_id)
        config = mcp_config_manager._cache.get(mcp_id)

        if not config:
            return {"id": mcp_id, "status": "not_found"}

        return {
            "id": mcp_id,
            "name": config.name,
            "transport_type": config.transport_type,
            "url": config.url if config.transport_type in ["sse", "streamable-http"] else None,
            "command": config.command,
            "args": config.args,
            "status": "running" if session else config.status,
            "tools_count": len(session.tools) if session else 0,
            "tools": list(session.tool_descriptions.keys()) if session else [],
            "error_message": config.error_message,
            # 重启统计信息
            "restart_count": session.restart_count if session else 0,
            "max_restart_count": self.MAX_RESTART_COUNT
        }

    def get_all_status(self) -> List[dict]:
        """获取所有 MCP 的状态"""
        return [self.get_server_status(mcp_id) for mcp_id in mcp_config_manager._cache.keys()]

    # ==================== 健康检查 ====================

    async def _health_check_loop(self):
        """后台健康检查（带指数退避）"""
        while True:
            try:
                await asyncio.sleep(self.HEALTH_CHECK_INTERVAL)
                await self._check_all_health()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning("Health check error: %s", e)

    async def _check_all_health(self):
        """检查所有 MCP 健康状态，自动重启失败的服务"""
        import time

        for mcp_id, session in list(self.sessions.items()):
            try:
                # 心跳检测：尝试列出工具
                await session.session.list_tools()

                # 如果之前是 error 状态，现在恢复了
                if session.config.status == "error":
                    logger.info("MCP %s recovered", session.config.name)
                    await mcp_config_manager.update_status(mcp_id, "active")
                    session.restart_count = 0  # 重置计数

            except Exception as e:
                logger.warning("MCP %s health check failed: %s", session.config.name, e)
                await self._handle_unhealthy_mcp(mcp_id, session, str(e))

    async def _handle_unhealthy_mcp(self, mcp_id: str, session: MCPSession, error_msg: str):
        """处理不健康的 MCP：判断是否需要重启"""
        import time

        now = time.time()
        config = session.config

        # 检查重启次数限制
        if session.restart_count >= self.MAX_RESTART_COUNT:
            logger.info("MCP %s reached max restart count (%d), stopping auto-restart",
                        config.name, session.restart_count)
            await mcp_config_manager.update_status(mcp_id, "failed", f"重启次数超限: {error_msg}")
            return

        # 计算指数退避时间
        backoff = min(
            self.RESTART_BACKOFF_BASE ** session.restart_count,
            self.RESTART_BACKOFF_MAX
        )

        # 检查是否需要等待退避时间
        if session.last_restart_time:
            elapsed = now - session.last_restart_time
            if elapsed < backoff:
                wait_time = backoff - elapsed
                logger.info("MCP %s waiting backoff %.0fs before restart",
                            config.name, wait_time)
                return

        # 尝试重启
        logger.info("Restarting MCP %s (attempt %d)...", config.name, session.restart_count + 1)
        await mcp_config_manager.update_status(mcp_id, "restarting", f"自动重启中...")

        try:
            await self.restart_server(mcp_id)
            logger.info("MCP %s restarted successfully", config.name)

            # 更新重启计数
            if mcp_id in self.sessions:
                self.sessions[mcp_id].restart_count += 1
                self.sessions[mcp_id].last_restart_time = time.time()

        except Exception as restart_error:
            logger.error("MCP %s restart failed: %s", config.name, restart_error)
            await mcp_config_manager.update_status(mcp_id, "error", f"重启失败: {restart_error}")

            # 即使重启失败，也更新计数
            if mcp_id in self.sessions:
                self.sessions[mcp_id].restart_count += 1
                self.sessions[mcp_id].last_restart_time = time.time()


# 全局实例
mcp_manager = MCPManager()