"""
Memory 模块 - 全局记忆系统

提供：
- PostgresStore 存储层（支持 pgvector 语义检索）
- 记忆工具（save/search/list/delete memory）
- 记忆数据结构定义
"""

from .store import init_store, close_store, get_store
from .tools import MEMORY_TOOLS, save_memory, search_memory, list_memories, delete_memory, set_memory_user
from .schemas import MemoryValue, MemoryItem, MemorySearchResult

__all__ = [
    # 存储层
    "init_store",
    "close_store",
    "get_store",
    # 工具
    "MEMORY_TOOLS",
    "save_memory",
    "search_memory",
    "list_memories",
    "delete_memory",
    "set_memory_user",
    # 数据结构
    "MemoryValue",
    "MemoryItem",
    "MemorySearchResult",
]
