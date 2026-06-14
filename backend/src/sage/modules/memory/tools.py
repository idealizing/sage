"""Memory tools — thin wrappers over :class:`MemoryService`.

Sprint 1 refactor: the actual logic lives in ``memory_service.py``. These
tool factories are per-request closures that capture ``user_id`` so the
underlying service can build the namespace from a ``Principal``.

The legacy global ``_current_user_id`` ContextVar and the ``MEMORY_TOOLS``
export have been removed — the per-request factory is the only safe path
(now and after the platform transformation).
"""
import json
from typing import List

from langchain_core.tools import tool

from sage.modules.knowledge.services.principal import Principal
from sage.modules.memory.memory_service import memory_service


def create_memory_tools(user_id: str) -> list:
    """Build memory tools bound to ``user_id`` for a single chat request.

    Lifecycle: ONE call per request. Do not share across requests.
    """
    principal = Principal.user(user_id, source="chat")
    svc = memory_service

    @tool
    async def save_memory(
        content: str,
        memory_type: str = "fact",
        confidence: float = 0.8,
    ) -> str:
        """保存一条记忆到用户的全局记忆库。

        当用户表达偏好、重要事实、计划时调用此工具。

        Args:
            content: 记忆内容（如"用户喜欢Python编程"）
            memory_type: 记忆类型 - entity/preference/fact/event
            confidence: 置信度 0.0-1.0

        Returns:
            记忆的 key（可用于后续删除）
        """
        try:
            key = await svc.save(
                content,
                principal=principal,
                memory_type=memory_type,
                confidence=confidence,
            )
            return f"记忆已保存: {key}"
        except Exception as e:
            return f"保存记忆失败: {str(e)}"

    @tool
    async def search_memory(query: str, limit: int = 5) -> str:
        """搜索用户的全局记忆库中与查询相关的记忆。

        使用语义相似度检索（如果已配置 pgvector），否则使用关键词匹配。

        Args:
            query: 搜索查询（如"用户喜欢什么编程语言"）
            limit: 返回数量限制

        Returns:
            匹配的记忆列表（JSON 格式）
        """
        try:
            records = await svc.search(query, principal=principal, limit=limit)
            if not records:
                return "未找到相关记忆"
            return json.dumps(
                [
                    {
                        "key": r.key,
                        "content": r.content,
                        "type": r.type,
                        "confidence": r.confidence,
                        "created_at": r.created_at,
                    }
                    for r in records
                ],
                ensure_ascii=False,
                indent=2,
            )
        except Exception as e:
            return f"搜索记忆失败: {str(e)}"

    @tool
    async def list_memories(memory_type: str | None = None) -> str:
        """列出用户的所有记忆。

        Args:
            memory_type: 可选，按类型筛选 (entity/preference/fact/event)

        Returns:
            记忆列表（JSON 格式）
        """
        try:
            records = await svc.list(principal=principal, memory_type=memory_type)
            if not records:
                return "当前没有保存的记忆"
            return json.dumps(
                [
                    {
                        "key": r.key,
                        "content": r.content,
                        "type": r.type,
                        "confidence": r.confidence,
                        "created_at": r.created_at,
                    }
                    for r in records
                ],
                ensure_ascii=False,
                indent=2,
            )
        except Exception as e:
            return f"获取记忆列表失败: {str(e)}"

    @tool
    async def delete_memory(key: str) -> str:
        """删除一条记忆。

        Args:
            key: 记忆的 key（由 save_memory 返回）

        Returns:
            操作结果
        """
        try:
            await svc.delete(key, principal=principal)
            return f"记忆 {key} 已删除"
        except Exception as e:
            return f"删除记忆失败: {str(e)}"

    return [save_memory, search_memory, list_memories, delete_memory]
