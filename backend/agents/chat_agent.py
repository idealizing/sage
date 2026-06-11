from dotenv import load_dotenv

load_dotenv()

import os
from typing import Any, Dict, List, Optional, AsyncIterator, Iterator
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
from agents.memory import MEMORY_TOOLS, get_store, set_memory_user

# RAG 工具
from rag.tools import RAG_TOOLS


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
    base_url=os.getenv("OPENAI_BASE_URL"),
    api_key=os.getenv("OPENAI_API_KEY"),
    model=os.getenv("MODEL_ID"),
    temperature=1,
    streaming=True
)

# 创建 VLM 实例
vlm = init_chat_model(
    model=os.getenv("VLM_MODEL_ID"),
    model_provider="openai",
    base_url=os.getenv("VLM_BASE_URL"),
    api_key=os.getenv("VLM_API_KEY")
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
        from agents.mcp.mcp_manager import mcp_manager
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

# 记忆工具（全局记忆，跨会话保留）
# MEMORY_TOOLS 已从 app.agents.memory 导入


# ==================== Agent 初始化 ====================

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from db.connection import pool


def init_compiled_agent(
    mcp_tools: List[BaseTool] = None,
    use_checkpointer: bool = True,
    mcp_names: List[str] = None,
    user_id: str = "default"
):
    """
    初始化 Agent

    Args:
        mcp_tools: MCP 工具列表（披露式加载时可为空）
        mcp_names: MCP 服务名称列表（用于披露式加载）
        user_id: 当前用户 ID（用于记忆隔离）
        use_checkpointer: 是否使用 checkpointer
        mcp_names: MCP 名称列表（用于系统提示）
    """
    if mcp_tools is None:
        mcp_tools = []

    # 合并所有工具：本地工具 + 记忆工具 + RAG 工具 + MCP 工具
    # 设置记忆用户隔离
    set_memory_user(user_id)

    all_tools = LOCAL_TOOLS + MEMORY_TOOLS + RAG_TOOLS + mcp_tools
    tool_names = [t.name for t in all_tools]
    print(f"🛠️ Agent 装载了 {len(all_tools)} 个工具: {tool_names}")

    checkpointer = AsyncPostgresSaver(pool) if use_checkpointer else None
    if not use_checkpointer:
        print("⚠️ Checkpointer 已禁用（调试模式）")

    # 获取全局记忆存储
    try:
        store = get_store()
        print("🧠 已连接全局记忆存储")
    except RuntimeError:
        store = None
        print("⚠️ 全局记忆存储未初始化")

    # 构建系统提示
    mcp_hint = ""
    if mcp_names:
        mcp_hint = f"\n\n**已连接的 MCP 服务**: {', '.join(mcp_names)}\n如需使用 MCP 工具，先调用 `list_mcp_tools` 查看可用工具列表。"

    system_prompt = f"""你是一个企业级智能助手。

**本地工具**:
- web_search: 网络搜索
- image_understanding: 图像理解
- list_mcp_tools: 查询 MCP 工具目录

**记忆工具** (全局记忆，跨会话保留):
- save_memory: 保存重要信息（如用户偏好、关键事实）
- search_memory: 搜索历史记忆
- list_memories: 查看所有记忆
- delete_memory: 删除记忆

**RAG 工具** (知识库检索):
- search_knowledge_base: 搜索知识库中的相关内容
- list_knowledge_collections: 查看所有知识库
- add_to_knowledge_base: 将重要信息保存到知识库
{mcp_hint}

**执行要求**:
1. 当用户表达偏好、重要事实、计划时，主动调用 save_memory 保存
2. 回答问题时，先 search_memory 查询是否有相关记忆
3. 如果用户问题可能涉及已上传的文档，调用 search_knowledge_base 检索
4. 如果用户消息包含图片 URL，调用 `image_understanding` 获取图片内容
5. 如果需要 MCP 工具但不确定有哪些，先调用 `list_mcp_tools` 查看
6. 记忆和知识库可跨会话使用，帮助你更好地��性化服务
"""

    agent = create_agent(
        model=llm,
        tools=all_tools,
        system_prompt=system_prompt,
        checkpointer=checkpointer,
        store=store
    )

    return agent
