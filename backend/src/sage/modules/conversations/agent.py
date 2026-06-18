from typing import Any, Dict, List, Optional, AsyncIterator, Iterator
import logging
from langchain_openai import ChatOpenAI
from langchain.chat_models import init_chat_model
from langchain_core.tools import BaseTool, tool
from langchain_core.messages import HumanMessage, AIMessage, AIMessageChunk, BaseMessage, SystemMessage
from langchain.agents import create_agent
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.outputs import ChatGenerationChunk

from langchain_tavily import TavilySearch

from pydantic import BaseModel, Field

# Memory 工具
from sage.modules.memory import get_store

from sage.core.settings import settings

logger = logging.getLogger(__name__)


class Reference(BaseModel):
    title: str = Field(description="the title of the web page cited in the answer")
    url: str = Field(description="the url of the web page cited in the answer")


class AnswerInfo(BaseModel):
    answer: str = Field(description="the final answer for user")
    reference: list[Reference] = Field(description="the web pages cited in the answer")


class DeepSeekChatOpenAI(ChatOpenAI):
    """
    支持 DeepSeek reasoning_content 的 ChatOpenAI 子类
    """

    def _convert_dict_to_message(self, _dict: Dict[str, Any]) -> BaseMessage:
        """将 API 响应字典转换为消息，提取 reasoning_content"""
        role = _dict.get("role", "assistant")
        content = _dict.get("content", "")
        reasoning_content = _dict.get("reasoning_content")

        if role == "assistant":
            additional_kwargs = {}
            if reasoning_content:
                additional_kwargs["reasoning_content"] = reasoning_content
            return AIMessage(content=content, additional_kwargs=additional_kwargs)

        return super()._convert_dict_to_message(_dict)

    def _convert_chunk_to_generation_chunk(
        self,
        chunk: dict,
        default_chunk_class: type,
        base_generation_info: dict | None,
    ):
        """处理流式响应中的 reasoning_content"""
        generation_chunk = super()._convert_chunk_to_generation_chunk(
            chunk, default_chunk_class, base_generation_info
        )

        if generation_chunk is None:
            return None

        message = generation_chunk.message
        if isinstance(message, AIMessageChunk):
            choices = chunk.get("choices", [])
            if choices:
                delta = choices[0].get("delta", {})
                reasoning_content = delta.get("reasoning_content")
                if reasoning_content:
                    if message.additional_kwargs is None:
                        message.additional_kwargs = {}
                    message.additional_kwargs["reasoning_content"] = reasoning_content

        return generation_chunk

    def _get_request_payload(
        self,
        input_,
        *,
        stop: List[str] | None = None,
        **kwargs,
    ) -> dict:
        """发送请求时正确传递 reasoning_content"""
        payload = super()._get_request_payload(input_, stop=stop, **kwargs)

        messages = payload.get("messages", [])
        for i, msg in enumerate(messages):
            if msg.get("role") == "assistant":
                original_messages = input_ if isinstance(input_, list) else []
                if i < len(original_messages):
                    orig_msg = original_messages[i]
                    if isinstance(orig_msg, AIMessage):
                        reasoning_content = orig_msg.additional_kwargs.get("reasoning_content")
                        if reasoning_content:
                            msg["reasoning_content"] = reasoning_content

        return payload


# 创建 LLM 实例
llm = DeepSeekChatOpenAI(
    base_url=settings.openai_base_url,
    api_key=settings.openai_api_key,
    model=settings.model_id,
    temperature=1,
    streaming=True
)

# 创建 VLM 实例
vlm = init_chat_model(
    model=settings.vlm_model_id,
    model_provider="openai",
    base_url=settings.vlm_base_url,
    api_key=settings.vlm_api_key
)


# ==================== 本地工具定义 ====================

@tool
def web_search(query: str):
    """Search the web for information
    args:
        query: search query
    """
    tavily = TavilySearch(max_results=5, topic="general")
    return tavily.invoke(query)


@tool
def image_understanding(image_url: str, query: str = "请描述这张图片的内容"):
    """Using VLM to understand image, get the text description
    args:
        image_url: 图片的 URL 地址或 Base64 编码字符串
        query: 针对图像的具体问题或指令
    """
    content = [
        {"type": "text", "text": query},
        {"type": "image_url", "image_url": {"url": image_url}}
    ]
    message = HumanMessage(content=content)
    response = vlm.invoke([message])
    return response.content


# MCP 管理器引用（延迟导入避免循环依赖）
_mcp_manager = None

def _get_mcp_manager():
    global _mcp_manager
    if _mcp_manager is None:
        from sage.modules.mcp.mcp_manager import mcp_manager
        _mcp_manager = mcp_manager
    return _mcp_manager


@tool
def list_mcp_tools():
    """列出所有可用的 MCP 工具及其描述。

    当你需要了解有哪些 MCP 工具可用时，调用此函数。
    返回工具名称和描述的列表，帮助你决定使用哪个工具。
    """
    manager = _get_mcp_manager()
    descriptions = manager.list_tool_descriptions()

    if not descriptions:
        return "当前没有运行中的 MCP 工具。"

    result = "可用的 MCP 工具：\n\n"
    for name, desc in descriptions.items():
        result += f"- **{name}**: {desc}\n"

    return result


LOCAL_TOOLS = [web_search, image_understanding, list_mcp_tools]

# 记忆工具（全局记忆，跨会话保留）— per-request 创建,见 create_memory_tools
from sage.modules.memory.tools import create_memory_tools


# ==================== Agent 初始化 ====================

# Session history is managed by message_store (chat_messages table);
# LangGraph checkpointer support was removed in rc.1.


def init_compiled_agent(
    mcp_tools: List[BaseTool] = None,
    mcp_names: List[str] = None,
    user_id: str = "default",
    rag_tool: Optional[BaseTool] = None,
):
    """
    Initialize a per-request Agent.

    Args:
        mcp_tools: optional list of MCP tools (lazy load also OK).
        mcp_names: list of MCP server names (hint in system prompt).
        user_id: per-request user id (passed to memory_tool closure).
        rag_tool: optional ``search_knowledge_base`` tool with server-side
            permission closure. When omitted, the Agent has no KB access.
    """
    if mcp_tools is None:
        mcp_tools = []

    # 记忆工具通过 per-request closure 注入 user_id,避免全局 ContextVar 串号
    memory_tools = create_memory_tools(user_id)

    # 工具列表顺序: rag_tool 在最前(优先被 Agent 注意),然后是记忆、本地、MCP
    all_tools: List[BaseTool] = []
    if rag_tool is not None:
        all_tools.append(rag_tool)
    all_tools.extend(memory_tools)
    all_tools.extend(LOCAL_TOOLS)
    all_tools.extend(mcp_tools)

    tool_names = [t.name for t in all_tools]
    logger.info("Agent loaded %d tools: %s", len(all_tools), tool_names)

    # 获取全局记忆存储
    try:
        store = get_store()
        logger.info("Connected to global memory store")
    except RuntimeError:
        store = None
        logger.warning("Global memory store not initialized")

    # 构建系统提示
    mcp_hint = ""
    if mcp_names:
        mcp_hint = f"\n\n**已连接的 MCP 服务**: {', '.join(mcp_names)}\n如需使用 MCP 工具，先调用 `list_mcp_tools` 查看可用工具列表。"

    system_prompt = f"""你是一个企业级智能助手。

**本地工具**:
- web_search: 网络搜索
- image_understanding: 图像理解
- list_mcp_tools: 查询 MCP 工具目录

**知识库工具**(当用户问题涉及内部资料时调用):
- search_knowledge_base: 检索企业内部文档/手册/制度/项目背景

**记忆工具** (全局记忆,跨会话保留):
- save_memory: 保存重要信息(如用户偏好、关键事实)。临时性记忆传 expires_in_days/expires_in_hours 自动遗忘
- save_goal_memory: 保存任务/计划/提醒(目标完成后自动遗忘)
- mark_memory_completed: 标记目标记忆已完成(立即从检索池移除)
- pin_memory: 钉选记忆(豁免自动遗忘)
- revive_memory: 恢复已遗忘的记忆
- search_memory: 搜索 active 历史记忆
- list_memories: 查看所有 active 记忆
- delete_memory: 永久删除记忆(不可恢复)

{mcp_hint}

**执行要求**:
1. 当用户表达永久偏好、重要事实时,主动调用 save_memory 保存
2. 当用户表达**临时性**信息(本周/本月有效)时,save_memory 时传 expires_in_days(优先用相对天数,不要算 UTC ISO)
3. 当用户表达**任务/计划/提醒**时,调用 save_goal_memory(content="提醒...", goal_description="什么算完成")
4. 当用户消息表明任务**已完成**时,立即调用 mark_memory_completed(key) —— 不要让过期任务污染后续检索
5. 用户说"忘了它/不要了"时,优先用 mark_memory_completed(可 revive);仅当用户明确说"永久删除"才用 delete_memory
6. 回答问题时,先 search_memory 查询是否有相关记忆
7. 如果用户消息包含图片 URL,调用 `image_understanding` 获取图片内容
8. 如果用户问"这个产品怎么用""文档第X章""内部资料""制度"等问题,**必须先调用 search_knowledge_base**
9. 闲聊/通用知识(科学/历史/常识)/纯创作,**不要调用 search_knowledge_base**
10. 检索结果不足时,明确告知用户知识库中没有找到依据,**不得编造内部事实**
11. 如果需要 MCP 工具但不确定有哪些,先调用 `list_mcp_tools` 查看
12. 记忆可跨会话使用,帮助你更好地个性化服务
"""

    agent = create_agent(
        model=llm,
        tools=all_tools,
        system_prompt=system_prompt,
        store=store
    )

    return agent
