"""
RAG Agent 工具
"""
import json
from typing import Optional
from langchain_core.tools import tool
from rag.database import vector_store
from rag.config import rag_config


@tool
async def search_knowledge_base(
    query: str,
    collection_name: Optional[str] = None,
    top_k: int = 3
) -> str:
    """搜索知识库中的相关内容。

    当用户提问的问题可能存在于已上传的文档中时，使用此工具进行检索。

    Args:
        query: 搜索查询（如"如何安装 Python"）
        collection_name: 可选，指定知识库名称（不说则搜索所有知识库）
        top_k: 返回最相关的片段数量（默认3）

    Returns:
        相关文档片段列表（包含内容、来源文件、相似度）
    """
    try:
        # 执行搜索
        if collection_name:
            results = await vector_store.search_by_collection_name(
                query=query,
                collection_name=collection_name,
                top_k=top_k
            )
        else:
            results = await vector_store.search(
                query=query,
                top_k=top_k
            )

        if not results:
            return "未找到相关内容。请确保知识库中已有上传的文档。"

        # 格式化输出
        output = f"找到 {len(results)} 条相关文档：\n\n"
        for i, result in enumerate(results, 1):
            output += f"**【{i}】{result['filename']}** (相似度: {result['similarity']:.2%})\n"
            output += f"```\n{result['content'][:500]}"
            if len(result['content']) > 500:
                output += "...（省略）"
            output += "\n```\n\n"

        return output

    except Exception as e:
        return f"检索失败: {str(e)}"


@tool
async def list_knowledge_collections() -> str:
    """列出所有可用的知识库。

    当需要了解有哪些知识库可用，或用户想查看已上传的文档时调用此工具。

    Returns:
        所有知识库的列表（包含名称、文档��量、片段数量）
    """
    try:
        collections = await vector_store.list_collections()

        if not collections:
            return "当前还没有创建任何知识库。请先创建一个知识库并上传文档。"

        output = f"共有 {len(collections)} 个知识库：\n\n"
        for col in collections:
            output += f"- **{col['name']}**\n"
            output += f"  - 描述: {col.get('description', '无')}\n"
            output += f"  - 文档数: {col.get('document_count', 0)}\n"
            output += f"  - 片段数: {col.get('chunk_count', 0)}\n"
            output += f"  - 创建时间: {col.get('created_at', '未知')[:10]}\n\n"

        return output

    except Exception as e:
        return f"获取知识库列表失败: {str(e)}"


@tool
async def add_to_knowledge_base(
    content: str,
    collection_name: str,
    source: str = "manual"
) -> str:
    """将重要信息保存到知识库。

    当用户提供重要的信息、笔记或希望保存的内容时使用。

    Args:
        content: 要保存的内容
        collection_name: 目标知识库名称
        source: 来源标记（默认 "manual"���

    Returns:
        保存结果
    """
    try:
        # 查找知识库
        collections = await vector_store.list_collections()
        collection_id = None
        for col in collections:
            if col['name'] == collection_name:
                collection_id = col['id']
                break

        if not collection_id:
            return f"知识库 '{collection_name}' 不存在。请先创建知识库。"

        # 简单分块（单条内容直接存储）
        from rag.text_splitter import text_splitter
        chunks = text_splitter.split_text(content)

        if not chunks:
            return "内容为空，保存失败"

        # 添加到知识库
        result = await vector_store.add_document(
            collection_id=collection_id,
            filename=f"manual_{source}.txt",
            file_type="txt",
            file_path="",
            content=content,
            chunks=chunks
        )

        return f"内容已保存到知识库 '{collection_name}'，共 {result['chunk_count']} 个片段"

    except Exception as e:
        return f"保存失败: {str(e)}"


# 导出工具列表
RAG_TOOLS = [search_knowledge_base, list_knowledge_collections, add_to_knowledge_base]