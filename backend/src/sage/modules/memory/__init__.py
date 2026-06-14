"""
Memory 模块 - 全局记忆系统

提供：
- PostgresStore 存储层（支持 pgvector 语义检索）
- 记忆服务（MemoryService — chat/MCP 共用）
- 记忆数据结构定义
"""

from .store import init_store, close_store, get_store
from .memory_service import memory_service, MemoryRecord
from .schemas import MemoryValue, MemoryItem, MemorySearchResult
from .tools import create_memory_tools

__all__ = [
    # 存储层
    "init_store",
    "close_store",
    "get_store",
    # 服务
    "memory_service",
    "MemoryRecord",
    "create_memory_tools",
    # 数据结构
    "MemoryValue",
    "MemoryItem",
    "MemorySearchResult",
]
