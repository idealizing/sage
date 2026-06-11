"""
记忆操作工具
- save_memory: 保存记忆
- search_memory: 语义搜索
- list_memories: 列出记忆
- delete_memory: 删除记忆
"""
import json
import contextvars
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from .schemas import MemoryValue
from sage.core.settings import settings
from .store import get_store
from uuid import uuid4

# 当前请求的用户 ID，通过 contextvars 实现请求级隔离
_current_user_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "memory_user_id", default="default"
)


def set_memory_user(user_id: str) -> None:
    """设置当前请求的用户 ID（在每次 Agent 调用前设置）"""
    _current_user_id.set(user_id)


def _ns():
    """获取当前用户的记忆命名空间"""
    return ("memories", "user", _current_user_id.get())


async def _extract_keyword_with_llm(content: str, memory_type: str) -> str:
    """使用LLM提取关键词标签"""
    if not content:
        return ""

    # 创建轻量级LLM实例（使用更快的模型）
    try:
        # 尝试使用更小的模型提取关键词
        llm = ChatOpenAI(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            model="deepseek-chat",  # 使用快速模型
            temperature=0,
            max_tokens=20
        )

        prompt = f"""从以下记忆内容中提取一个简短的关键词标签（最多6个字）。
要求：
1. 只返回关键词，不要解释
2. 不要包含"用户"、"喜欢"等通用词
3. 提取核心信息

记忆类型: {memory_type}
记忆内容: {content}

关键词:"""

        response = await llm.ainvoke(prompt)
        keyword = response.content.strip().replace("关键词：", "").replace("关键词:", "")
        # 限制长度
        if len(keyword) > 8:
            keyword = keyword[:8]
        return keyword
    except Exception as e:
        # LLM调用失败时，使用简单规则提取
        print(f"LLM提取关键词失败: {e}")
        return _extract_keyword_simple(content, memory_type)


def _extract_keyword_simple(content: str, memory_type: str) -> str:
    """简单规则提取关键词（LLM失败时的fallback）"""
    if not content:
        return ""

    keywords = {
        "Python": "Python", "VS Code": "VS Code", "IDE": "IDE",
        "爬山": "爬山", "科幻": "科幻", "深度学习": "深度学习",
        "AI": "AI", "Agent": "Agent", "阅读": "阅读", "编程": "编程",
        "软件工程师": "软件工程师", "工程师": "工程师"
    }

    for kw in keywords:
        if kw in content:
            return keywords[kw]

    # 去除常见前缀
    text = content
    for prefix in ["用户是", "用户是一名", "用户喜欢", "用户偏好", "用户正在", "用户希望"]:
        if text.startswith(prefix):
            text = text[len(prefix):]
            break

    return text[:6] if len(text) > 6 else text


@tool
async def save_memory(
    content: str,
    memory_type: str = "fact",
    confidence: float = 0.8
) -> str:
    """保存一条记忆到全局记忆库。

    当用户表达偏好、重要事实、计划时调用此工具。

    Args:
        content: 记忆内容（如"用户喜欢Python编程"）
        memory_type: 记忆类型 - entity/preference/fact/event
        confidence: 置信度 0.0-1.0

    Returns:
        记忆的 key（可用于后续删除）
    """
    try:
        store = get_store()
        namespace = _ns()
        key = str(uuid4())

        # 使用LLM提取关键词
        keyword = await _extract_keyword_with_llm(content, memory_type)

        memory = MemoryValue(
            type=memory_type,
            content=content,
            keyword=keyword,
            confidence=confidence
        )

        await store.aput(namespace, key, memory.model_dump())
        return f"记忆已保存: {key}"
    except Exception as e:
        return f"保存记忆失败: {str(e)}"


@tool
async def search_memory(
    query: str,
    limit: int = 5
) -> str:
    """搜索全局记忆库中与查询相关的记忆。

    使用语义相似度检索（如果已配置 pgvector），否则使用关键词匹配。

    Args:
        query: 搜索查询（如"用户喜欢什么编程语言"）
        limit: 返回数量限制

    Returns:
        匹配的记忆列表（JSON格式）
    """
    try:
        store = get_store()
        namespace = _ns()

        results = await store.asearch(namespace, query=query, limit=limit)

        if not results:
            return "未找到相关记忆"

        memories = []
        for item in results:
            memories.append({
                "key": item.key,
                "content": item.value.get("content"),
                "type": item.value.get("type"),
                "confidence": item.value.get("confidence"),
                "created_at": item.value.get("created_at", "")[:19]
            })

        return json.dumps(memories, ensure_ascii=False, indent=2)
    except Exception as e:
        return f"搜索记忆失败: {str(e)}"


@tool
async def list_memories(
    memory_type: str | None = None
) -> str:
    """列出所有记忆。

    Args:
        memory_type: 可选，按类型筛选 (entity/preference/fact/event)

    Returns:
        记忆列表（JSON格式）
    """
    try:
        store = get_store()
        namespace = _ns()

        # search without query returns all (with pagination)
        results = await store.asearch(namespace, limit=100)

        if memory_type:
            results = [r for r in results if r.value.get("type") == memory_type]

        if not results:
            return "当前没有保存的记忆"

        memories = []
        for item in results:
            memories.append({
                "key": item.key,
                "content": item.value.get("content"),
                "type": item.value.get("type"),
                "confidence": item.value.get("confidence"),
                "created_at": item.value.get("created_at", "")[:19]
            })

        return json.dumps(memories, ensure_ascii=False, indent=2)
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
        store = get_store()
        namespace = _ns()

        await store.adelete(namespace, key)
        return f"记忆 {key} 已删除"
    except Exception as e:
        return f"删除记忆失败: {str(e)}"


# 导出工具列表
MEMORY_TOOLS = [save_memory, search_memory, list_memories, delete_memory]
